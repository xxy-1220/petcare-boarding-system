"""店员侧预约管理接口：列表、下拉数据、开单/编辑、状态流转、删除。

约定：所有接口返回统一 JSON（core.responses.ok/fail），前端 Ajax 局部刷新。
"""

from django.db.models import Q
from django.shortcuts import render

from archive.models import Pet, Room, ServiceType
from core.pagination import paginate
from core.responses import fail, form_errors, ok

from .capacity import booking_capacity_error
from .forms import BookingForm
from .models import Booking
from .policies import apply_cancel, apply_no_show


def bookings_page(request):
    """预约管理页面壳：表格由前端调 /api/bookings/ 填充。"""
    return render(request, "bookings.html")


def booking_options(request):
    """开单弹窗的下拉数据：宠物、房间、服务、状态。

    显示文本里带上主人/手机（宠物）、房型（房间）、单价（服务），
    店员不用记编号就能选对。
    """
    pets = [
        {"id": p.id, "name": f"{p.name}（{p.owner.name} {p.owner.phone}）"}
        for p in Pet.objects.select_related("owner").all()
    ]
    rooms = [
        {"id": r.id, "name": f"{r.code}（{r.get_room_type_display()}）"}
        for r in Room.objects.all()
    ]
    services = [
        {"id": s.id, "name": f"{s.name}（{s.price}元/{s.get_unit_display()}）", "unit": s.unit, "price": str(s.price)}
        for s in ServiceType.objects.all()
    ]
    statuses = [{"value": key, "label": label} for key, label in Booking.STATUS_CHOICES]
    return ok({"pets": pets, "rooms": rooms, "services": services, "statuses": statuses})


def booking_list(request):
    """预约列表：关键字 + 状态 + 来源 三条件组合筛选，带分页。

    来源筛选 source=customer 表示"客户自助提交的单"，
    判定方式是经办人存在且经办人绑定了主人档案（店员账号没有 owner_profile）。
    """
    keyword = request.GET.get("q", "").strip()
    status = request.GET.get("status", "").strip()
    source = request.GET.get("source", "").strip()

    # select_related 一次把四层关联捞出来，避免列表 20 行触发几十次查询
    queryset = Booking.objects.select_related("pet__owner", "room", "service", "created_by")
    if keyword:
        # 五个字段模糊匹配：宠物名、主人名、主人手机、房间号、服务名
        queryset = queryset.filter(
            Q(pet__name__icontains=keyword)
            | Q(pet__owner__name__icontains=keyword)
            | Q(pet__owner__phone__icontains=keyword)
            | Q(room__code__icontains=keyword)
            | Q(service__name__icontains=keyword)
        )
    if status:
        # 直接按 status 过滤，新增的 no_show 自动生效（状态值来自 STATUS_CHOICES）
        queryset = queryset.filter(status=status)
    if source == "customer":
        # 客户自助提交的单子：经办人是绑定了主人档案的客户账号
        queryset = queryset.filter(
            created_by__isnull=False, created_by__owner_profile__isnull=False
        )

    objects, meta = paginate(queryset.order_by("-id"), request.GET.get("page", 1))
    items = [
        {
            "id": obj.id,
            "pet_id": obj.pet_id,
            "room_id": obj.room_id or "",
            "service_id": obj.service_id,
            "pet_name": obj.pet.name,
            "owner_name": obj.pet.owner.name,
            "owner_phone": obj.pet.owner.phone,
            "room_code": obj.room.code if obj.room else "",
            "service_name": obj.service.name,
            "check_in": obj.check_in.strftime("%Y-%m-%d"),
            "check_out": obj.check_out.strftime("%Y-%m-%d"),
            "days": obj.days,
            "amount": str(obj.amount),               # Decimal 转字符串，避免 JSON 浮点误差
            "status": obj.status,
            "status_display": obj.get_status_display(),
            "created_by": obj.created_by.username if obj.created_by else "",
            "created_at": obj.created_at.strftime("%Y-%m-%d %H:%M"),
            # 取消结算三字段：前端金额列据此显示"已退 ¥X / 扣 ¥X"
            "refund_amount": str(obj.refund_amount),
            "cancel_fee": str(obj.cancel_fee),
            "cancel_type": obj.cancel_type,
            "cancel_type_display": obj.get_cancel_type_display() if obj.cancel_type else "",
        }
        for obj in objects
    ]
    return ok({"items": items, "page": meta})


def booking_save(request, pk=None):
    """新建或编辑预约。pk 有值 = 编辑，没有 = 新建。

    新建时先过"预约总量闸门"，满了直接拒绝，不进表单校验。
    """
    instance = None
    if pk is not None:
        instance = Booking.objects.filter(pk=pk).first()
        if instance is None:
            return fail({"__all__": ["该预约不存在或已被删除"]})
    else:
        # 只有新建才检查容量；编辑已有单不占新增额度
        error = booking_capacity_error()
        if error:
            return fail(error)

    form = BookingForm(request.POST, instance=instance)
    if form.is_valid():
        obj = form.save(commit=False)
        # 经办人由后端取当前登录用户，不让前端传参（任务书"业务记录自动关联登录用户"）
        if instance is None and request.user.is_authenticated:
            obj.created_by = request.user
        obj.save()  # 这里才触发 save() 自动算 days/amount
        return ok({"id": obj.id, "days": obj.days, "amount": str(obj.amount)})
    return fail(form_errors(form))


def booking_status(request, pk):
    """状态流转：入住、完成、取消、未到店。

    关键分支：目标状态是"取消/未到店"时，不能简单改 status，
    要走取消政策结算退款与扣款，否则账目和口径都会错。
    """
    if request.method != "POST":
        return fail({"__all__": ["请使用 POST 修改状态"]})
    obj = Booking.objects.filter(pk=pk).first()
    if obj is None:
        return fail({"__all__": ["该预约不存在或已被删除"]})
    status = request.POST.get("status", "").strip()
    # 状态值必须是 STATUS_CHOICES 里的，防止前端乱传
    if status not in dict(Booking.STATUS_CHOICES):
        return fail({"status": ["状态值不合法"]})

    # 取消：按免费窗口判定，返回退款/扣款结果给前端提示
    if status == "cancelled" and obj.status in ("pending", "staying"):
        preview = apply_cancel(obj)
        return ok({
            "id": obj.id, "status": obj.status, "status_display": obj.get_status_display(),
            "refund_amount": str(preview["refund"]), "cancel_fee": str(preview["fee"]),
            "cancel_type": obj.cancel_type,
        })
    # 未到店：不退款，扣款全额
    if status == "no_show" and obj.status in ("pending", "staying"):
        apply_no_show(obj)
        return ok({
            "id": obj.id, "status": obj.status, "status_display": obj.get_status_display(),
            "refund_amount": str(obj.refund_amount), "cancel_fee": str(obj.cancel_fee),
            "cancel_type": obj.cancel_type,
        })

    # 入住 / 完成这类不涉及钱的状态，直接改字段即可
    obj.status = status
    obj.save(update_fields=["status"])
    return ok({"id": obj.id, "status": obj.status, "status_display": obj.get_status_display()})


def booking_delete(request, pk):
    """物理删除预约（主要用于清理录错的单，正常业务应走"取消"）。"""
    obj = Booking.objects.filter(pk=pk).first()
    if obj is None:
        return fail({"__all__": ["该预约不存在或已被删除"]})
    obj.delete()
    return ok({"id": pk})
