"""公共页面：店员登录/登出、验证码、首页看板、站内提醒、客户公开查询。

这里的视图分两类：
- 普通 HTML 页面：登录页、看板、提醒页、查询页，直接 render 模板；
- JSON 接口：公开查询（/api/public/query/），走统一 ok/fail 结构。
"""

import re

from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from .captcha import generate_code, render_image
from .responses import fail, ok

# 手机号规则：1 开头、第二位 3-9、共 11 位（与 archive.models.phone_validator 保持一致）
PHONE_RE = re.compile(r"^1[3-9]\d{9}$")


def login_view(request):
    """店员登录：验证码 → 账号密码 → 启用状态，三重校验。

    错误信息逐级给出（验证码错 / 账号密码错 / 账号被禁用），
    比统一报"登录失败"更好排查，也是课程要求"登录失败给出提示"。
    """
    if request.user.is_authenticated:
        return redirect("index")

    error = None
    username = ""

    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")
        captcha_input = request.POST.get("captcha", "").strip().upper()
        # pop 而不是 get：验证码取出来就销毁，防止同一张图被反复提交试探
        expected = request.session.pop("captcha_code", "")

        if not captcha_input:
            error = "请输入验证码"
        elif not expected or captcha_input != expected.upper():
            error = "验证码不正确，请点击图片刷新后重试"
        else:
            # authenticate 内部会比对哈希，密码不落明文
            user = authenticate(request, username=username, password=password)
            if user is None:
                error = "用户名或密码错误"
            elif not user.is_active:
                error = "该账号已被禁用"
            else:
                # login 会把用户 id 写进 session，登录态从此由中间件识别
                login(request, user)
                return redirect("index")

    # 回填 username，失败后不用让用户重打账号
    return render(request, "login.html", {"error": error, "username": username})


def logout_view(request):
    """登出：清空 session 并回登录页。"""
    logout(request)
    return redirect("login")


def captcha_view(request):
    """动态验证码图片：生成 → 存 session → 返回 PNG。

    加 no-store 是因为浏览器会缓存同 URL 的图片，
    不加的话点"刷新"可能看到同一张图。
    """
    code = generate_code()
    request.session["captcha_code"] = code
    buffer = render_image(code)
    response = HttpResponse(buffer.getvalue(), content_type="image/png")
    response["Cache-Control"] = "no-store, no-cache, must-revalidate"
    return response


@login_required
def index_view(request):
    """店员首页看板：8 个指标 + 最近 6 条预约 + 未读提醒。

    指标全部用 count()/filter().count() 实时算，没有额外的汇总表，
    门店数据量小，实时算反而不会出现"汇总表和明细对不上"的问题。
    """
    from archive.models import Owner, Pet, Room
    from booking.models import Booking

    today = timezone.localdate()
    stats = {
        "owner_total": Owner.objects.count(),                                          # 主人档案总数
        "pet_total": Pet.objects.count(),                                              # 宠物档案总数
        "room_total": Room.objects.count(),                                            # 门店房间数
        "booking_total": Booking.objects.count(),                                       # 累计预约单数
        "today_booking": Booking.objects.filter(created_at__date=today).count(),         # 今日新开单
        "staying": Booking.objects.filter(status="staying").count(),                     # 在住
        "pending": Booking.objects.filter(status="pending").count(),                     # 待入住
        "pending_customer": Booking.objects.filter(                                    # 客户自助待确认
            status="pending", created_by__isnull=False, created_by__owner_profile__isnull=False
        ).count(),
    }
    # select_related 一次把宠物/主人/服务/房间捞出来，避免模板里逐行触发 N+1 查询
    recent = Booking.objects.select_related("pet__owner", "service", "room").order_by("-created_at")[:6]

    from .models import StaffNotice

    notices = list(StaffNotice.objects.filter(is_read=False)[:3])
    return render(request, "index.html", {"stats": stats, "recent": recent, "notices": notices})


# ---------- 店员站内提醒 ----------
def notices_page(request):
    """消息提醒列表：倒序前 80 条 + 未读条数。"""
    from .models import StaffNotice

    queryset = StaffNotice.objects.all()
    return render(
        request,
        "notices.html",
        {
            "items": list(queryset[:80]),                            # 一次最多展示 80 条，防止页面过重
            "unread": queryset.filter(is_read=False).count(),
        },
    )


def notice_read(request, pk):
    """把一条提醒标记为已读；带 link 的直接跳过去。

    只接受 POST，避免被聊天软件/浏览器预取链接时"误标已读"。
    """
    from .models import StaffNotice

    notice = get_object_or_404(StaffNotice, pk=pk)
    if request.method == "POST":
        notice.is_read = True
        notice.save(update_fields=["is_read"])  # 只更新这一个字段，不整行重写
        if notice.link:
            return redirect(notice.link)
    return redirect("notices_page")


def notice_read_all(request):
    """全部标为已读：一条 UPDATE 批量处理，不逐条循环。"""
    from .models import StaffNotice

    if request.method == "POST":
        StaffNotice.objects.filter(is_read=False).update(is_read=True)
    return redirect("notices_page")


# ---------- 客户自助查询（公开、只读） ----------
def owner_query(request):
    """免登录查询页：只渲染空壳，数据由下面的接口提供。

    该路径在 LOGIN_EXEMPT_PATHS 白名单里，所以不需要登录。
    """
    return render(request, "query.html")


def _mask_phone(phone: str) -> str:
    """手机号脱敏成 138****0001，公开页面不暴露完整号码。"""
    if not phone or len(phone) < 7:
        return phone or ""
    return phone[:3] + "****" + phone[-4:]


def public_query(request):
    """公开查询接口：手机号 + 宠物名双要素 → 返回宠物档案与全部预约记录。

    双要素是刻意设计的：只凭手机号能查到别人家宠物的寄养记录，属隐私泄露，
    所以必须同时知道宠物名，而宠物名是门店和主人都知道的"暗号"。
    """
    if request.method != "POST":
        return fail({"__all__": ["请通过查询表单提交"]})

    phone = request.POST.get("phone", "").strip()
    pet_name = request.POST.get("pet_name", "").strip()

    if not PHONE_RE.match(phone):
        return fail({"phone": ["请输入门店登记时使用的 11 位手机号"]})
    if not pet_name:
        return fail({"pet_name": ["请输入宠物名，例如「团子」"]})

    from archive.models import Pet

    # 用 owner__phone 关联查询：一条 SQL 同时卡住手机号和宠物名
    pet = Pet.objects.select_related("owner").filter(owner__phone=phone, name=pet_name).first()
    if pet is None:
        # 不区分"手机号错"还是"宠物名错"，避免被用来枚举档案
        return fail({"__all__": ["没有查到这只宠物，请核对手机号和宠物名是否与门店登记的一致"]})

    records = []
    for booking in pet.bookings.select_related("room", "service").order_by("-check_in"):
        records.append(
            {
                "check_in": booking.check_in.strftime("%Y-%m-%d"),
                "check_out": booking.check_out.strftime("%Y-%m-%d"),
                "days": booking.days,
                "amount": str(booking.amount),
                "status": booking.status,
                "status_display": booking.get_status_display(),
                "room": booking.room.code if booking.room else "",
                "service": booking.service.name,
            }
        )

    active = [item for item in records if item["status"] in ("pending", "staying")]

    return ok(
        {
            "pet": {
                "name": pet.name,
                "species": pet.get_species_display(),
                "breed": pet.breed,
                "weight": str(pet.weight) if pet.weight is not None else "",
                "birthday": pet.birthday.strftime("%Y-%m-%d") if pet.birthday else "",
                "photo": pet.photo.url if pet.photo else "",
                "note": pet.note,
            },
            # 主人姓名照实给，手机号脱敏：亲戚朋友代查时也用得上，但不泄露完整号码
            "owner": {"name": pet.owner.name, "phone": _mask_phone(pet.owner.phone)},
            "records": records,
            "active_count": len(active),  # 未完成的单数，前端用来标"进行中"
        }
    )
