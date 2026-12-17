"""客户中心视图：注册、登录、主页、宠物、资料、预约、取消。

和店员侧的区别：
- 权限靠 @customer_required（必须有 Owner 档案），不靠 is_staff
- 交互以表单 + messages 为主（页面重定向），不全是 Ajax
- 所有查询都限定 owner=request.owner，天然防越权
"""

from functools import wraps
from datetime import date, timedelta

from django.contrib import messages
from django.contrib.auth import authenticate
from django.contrib.auth import login as auth_login
from django.contrib.auth import logout as auth_logout
from django.contrib.auth.models import User
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Sum
from django.db.models.deletion import ProtectedError
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from archive.models import Owner, Pet
from core.notices import notify_customer_booking, notify_customer_cancel
from core.responses import ok
from booking.capacity import booking_capacity
from booking.models import Booking
from booking.policies import apply_cancel

from .forms import (
    CustomerBookingForm,
    CustomerLoginForm,
    CustomerPetForm,
    CustomerProfileForm,
    CustomerRegisterForm,
)
from .services import availability_for, pick_room


def customer_required(func):
    """装饰器：只允许"绑定了 Owner 档案"的账号进入客户中心。

    - 没有 owner_profile（比如店员账号）→ 踢回客户登录页
    - 有档案 → 把 owner 挂到 request 上，后续视图不用再查一次
    """

    @wraps(func)
    def wrapper(request, *args, **kwargs):
        owner = getattr(request.user, "owner_profile", None)
        if owner is None:
            return redirect("portal_login")
        request.owner = owner
        return func(request, *args, **kwargs)

    return wrapper


# ---------- 注册 / 登录 ----------
def portal_login(request):
    """客户登录：验证码 → 账号密码 → 必须是客户账号（店员账号走错入口会提示）。"""
    if request.user.is_authenticated:
        # 已登录：客户回主页，店员回后台首页
        owner = getattr(request.user, "owner_profile", None)
        return redirect("portal_home" if owner else "index")

    form = CustomerLoginForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        # pop 一次性消费验证码，防止同一张图被反复试探
        expected = request.session.pop("captcha_code", "")
        captcha_input = form.cleaned_data["captcha"].strip().upper()
        if not expected or captcha_input != expected.upper():
            form.add_error("captcha", "验证码不正确，请点击图片刷新后重试")
        else:
            user = authenticate(
                request,
                username=form.cleaned_data["username"],
                password=form.cleaned_data["password"],
            )
            if user is None:
                form.add_error(None, "账号或密码错误")
            elif not user.is_active:
                form.add_error(None, "该账号已被禁用")
            elif getattr(user, "owner_profile", None) is None:
                # 店员没有 owner_profile，从客户入口登录会被挡住并给出正确入口提示
                form.add_error(None, "这是店员账号，请从页面底部的「店员登录」入口进入")
            else:
                auth_login(request, user)
                messages.success(request, f"欢迎回来，{user.first_name or user.username}")
                return redirect("portal_home")

    return render(request, "portal_login.html", {"form": form})


@transaction.atomic
def _create_customer_account(form):
    """建客户账号：档案 + 账号 + 绑定关系，三步必须一起成功（事务保护）。

    流程：
    1) 手机号已有档案 → 复用（老客户）；没有 → 新建档案
    2) create_user 建账号（密码走哈希）
    3) 把账号挂到档案的 user 字段；档案原来没住址就用注册填的补上
    """
    data = form.cleaned_data
    address = (data.get("address") or "").strip()

    owner = Owner.objects.filter(phone=data["phone"]).first()
    if owner is None:
        owner = Owner.objects.create(name=data["name"], phone=data["phone"], address=address)

    user = User.objects.create_user(
        username=data["username"], password=data["password"], first_name=data["name"]
    )

    owner.user = user
    updated_fields = ["user"]
    if not owner.address and address:
        # 老客户档案里没地址时，把注册时填的补进去（只补空值，不覆盖门店已录的）
        owner.address = address
        updated_fields.append("address")
    owner.save(update_fields=updated_fields)
    return user


def portal_register(request):
    """客户注册：表单校验（含老客户归属验证）→ 建号 → 直接登录进主页。"""
    if request.user.is_authenticated:
        return redirect("portal_home")

    form = CustomerRegisterForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = _create_customer_account(form)
        auth_login(request, user)
        messages.success(request, "注册成功，开始为你的毛孩子安排寄养吧")
        return redirect("portal_home")

    return render(request, "portal_register.html", {"form": form})


def portal_logout(request):
    """客户登出。"""
    auth_logout(request)
    return redirect("portal_login")


# ---------- 客户首页 ----------
@customer_required
def portal_home(request):
    """客户主页：5 项统计 + 可切日期的房位余量 + 最近 5 条预约。"""
    owner = request.owner
    bookings = Booking.objects.filter(pet__owner=owner).select_related("pet", "service", "room")
    stats = {
        "pet_total": owner.pets.count(),
        "booking_total": bookings.count(),
        "pending": bookings.filter(status="pending").count(),
        "staying": bookings.filter(status="staying").count(),
        # 累计消费：排除已取消（取消单没真正消费），用数据库 SUM 聚合
        "spent": bookings.exclude(status="cancelled").aggregate(total=Sum("amount"))["total"] or 0,
    }
    today = timezone.localdate()

    # 床位按入住日期占用，所以房位要按"某一天"看：
    # 默认今天，可通过 ?d=YYYY-MM-DD 切到未来 30 天内任意一天
    selected = today
    raw_day = (request.GET.get("d") or "").strip()
    if raw_day:
        try:
            parsed = date.fromisoformat(raw_day)
        except ValueError:
            parsed = today  # 非法日期静默回退到今天，不让页面报错
        if today <= parsed <= today + timedelta(days=30):
            selected = parsed

    # 查"所选那一天"一天的余位（区间取 [selected, selected+1)）
    availability = availability_for(selected, selected + timedelta(days=1))
    quick = [
        (today, "今天"),
        (today + timedelta(days=1), "明天"),
        (today + timedelta(days=3), "三天后"),
        (today + timedelta(days=7), "一周后"),
    ]
    recent = bookings.order_by("-created_at")[:5]
    return render(
        request,
        "portal_home.html",
        {
            "stats": stats,
            "recent": recent,
            "owner": owner,
            "availability": availability,
            "today": today,
            "selected": selected,
            "quick": quick,
        },
    )


# ---------- 我的宠物 ----------
@customer_required
def portal_pets(request):
    """我的宠物：一页搞定增、改、删（POST 里用 action 区分保存还是删除）。"""
    owner = request.owner

    if request.method == "POST":
        action = request.POST.get("action", "save")

        if action == "delete":
            # 加 owner=owner 是防越权的关键：不能删别人的宠物
            pet = get_object_or_404(Pet, pk=request.POST.get("id"), owner=owner)
            try:
                pet.delete()
                messages.success(request, f"已删除宠物「{pet.name}」")
            except ProtectedError:
                # 已有预约引用的宠物删不掉（外键 PROTECT），给出可操作提示
                messages.error(request, "这只宠物已有预约记录，不能删除，可联系门店处理")
            return redirect("portal_pets")

        pk = request.POST.get("id") or None
        instance = get_object_or_404(Pet, pk=pk, owner=owner) if pk else None
        form = CustomerPetForm(request.POST, request.FILES, instance=instance, owner=owner)
        if form.is_valid():
            pet = form.save(commit=False)
            pet.owner = owner  # 主人由后端强制指定，表单里没有 owner 字段，防止伪造
            pet.save()
            messages.success(request, f"宠物「{pet.name}」资料已保存")
            return redirect("portal_pets")
        # 校验失败：带着错误重新渲染，输入内容不丢
        return render(
            request, "portal_pets.html", {"pets": owner.pets.all(), "form": form, "editing": instance}
        )

    edit_id = request.GET.get("edit")
    instance = get_object_or_404(Pet, pk=edit_id, owner=owner) if edit_id else None
    form = CustomerPetForm(instance=instance, owner=owner)
    return render(request, "portal_pets.html", {"pets": owner.pets.all(), "form": form, "editing": instance})


# ---------- 我的资料 ----------
@customer_required
def portal_profile(request):
    """我的资料：改名与住址，同时同步更新账号的 first_name。

    手机号故意不在这里改 —— 它是档案归属的凭据，只能门店改。
    """
    owner = request.owner

    if request.method == "POST":
        form = CustomerProfileForm(request.POST)
        if form.is_valid():
            owner.name = form.cleaned_data["name"].strip()
            owner.address = (form.cleaned_data["address"] or "").strip()
            owner.save(update_fields=["name", "address"])

            # 两处都改才一致：owner.name 是业务档案，user.first_name 是导航栏显示名
            request.user.first_name = owner.name
            request.user.save(update_fields=["first_name"])

            messages.success(request, "资料已更新")
            return redirect("portal_profile")
    else:
        form = CustomerProfileForm(initial={"name": owner.name, "address": owner.address})

    return render(request, "portal_profile.html", {"form": form, "owner": owner})


# ---------- 新建预约 ----------
@customer_required
def portal_booking(request):
    """客户自助预约：容量闸 → 表单校验 → 自动分房 → 业务校验 → 落库 → 发提醒。"""
    owner = request.owner

    if not owner.pets.exists():
        messages.info(request, "请先添加一只宠物，再来预约寄养")
        return redirect("portal_pets")

    capacity = booking_capacity()

    if request.method == "POST":
        # 第一道闸：未完成单总量（待入住 + 在住）已满，直接拒，不进表单
        if capacity["full"]:
            messages.error(
                request,
                "本店未完成预约已达上限 {} 单，暂不接收新预约，请稍后再约或联系门店".format(capacity["limit"]),
            )
            return redirect("portal_booking")

        form = CustomerBookingForm(request.POST, owner=owner)
        if form.is_valid():
            cleaned = form.cleaned_data
            service = cleaned["service"]
            room = None
            # 只有按天计价的寄养服务才需要房间；洗护/接送不占床位
            if service.unit == "day":
                room = pick_room(cleaned["pet"], cleaned["check_in"], cleaned["check_out"])
                if room is None:
                    form.add_error(None, "这个时间段房位已满，请换个日期或联系门店安排")

            if not form.errors:
                booking = Booking(
                    pet=cleaned["pet"],
                    service=service,
                    room=room,
                    check_in=cleaned["check_in"],
                    check_out=cleaned["check_out"],
                    created_by=request.user,  # 经办人记客户账号，店员侧据此识别"客户自助单"
                )
                try:
                    # 关键：Booking.save() 本身不跑校验，必须显式 full_clean()
                    # 用来兜住"同一宠物时段重叠""房间容量已满"这类模型层规则
                    booking.full_clean()
                except ValidationError as error:
                    for field, errs in error.message_dict.items():
                        # 客户表单里没有 room 字段，所以房间冲突的错误挂到表单顶部
                        target = None if field in ("__all__", "room") else field
                        form.add_error(target, errs[0])
                else:
                    booking.save()  # 这里才自动算 days 与 amount
                    notify_customer_booking(booking)  # 给店员发一条待办提醒
                    messages.success(
                        request,
                        f"预约已提交：{booking.pet.name} · {service.name} · "
                        f"{booking.check_in} 至 {booking.check_out}，金额 ¥{booking.amount}，等待门店确认",
                    )
                    return redirect("portal_bookings")
    else:
        form = CustomerBookingForm(owner=owner)

    today = timezone.localdate()
    availability = availability_for(today, today + timedelta(days=1))
    return render(
        request,
        "portal_booking.html",
        {"form": form, "availability": availability, "today": today, "capacity": capacity},
    )


@customer_required
def availability_api(request):
    """客户预约页实时余位接口：?check_in=YYYY-MM-DD&check_out=YYYY-MM-DD。

    日期解析失败或区间不合法都静默兜底（回今天/次日），保证页面不会因为手输日期而报错。
    """
    today = timezone.localdate()
    try:
        check_in = date.fromisoformat(request.GET.get("check_in", ""))
        check_out = date.fromisoformat(request.GET.get("check_out", ""))
    except ValueError:
        check_in, check_out = today, today + timedelta(days=1)

    if check_out <= check_in:
        check_out = check_in + timedelta(days=1)  # 至少算一天，避免除零/空区间

    return ok(availability_for(check_in, check_out))


@customer_required
def portal_bookings(request):
    """我的预约列表：按入住日倒序；同时把免费取消窗口传给模板用于显示规则说明。"""
    owner = request.owner
    bookings = (
        Booking.objects.filter(pet__owner=owner).select_related("pet", "service", "room").order_by("-check_in")
    )
    return render(request, "portal_bookings.html", {"bookings": bookings, "free_cancel_hours": settings.FREE_CANCEL_HOURS})


@customer_required
def booking_cancel(request, pk):
    """客户自助取消：按取消政策结算，免费窗口内全额退、超时不退。

    权限：get_object_or_404(Booking, pk=pk, pet__owner=owner)
    —— 只能取消自己宠物的单，拿别人的 id 会直接 404。
    """
    owner = request.owner
    booking = get_object_or_404(Booking, pk=pk, pet__owner=owner)

    if request.method != "POST":
        return redirect("portal_bookings")

    if booking.status not in ("pending", "staying"):
        messages.error(request, "这个预约当前状态不能取消")
    else:
        preview = apply_cancel(booking)  # 计算 + 落库（退款额、扣款额、取消类型、取消时间）
        notify_customer_cancel(booking)  # 通知店员"床位空出来了"
        if preview["free"]:
            messages.success(
                request, "已取消「{}」的预约，¥{} 全额退回".format(booking.pet.name, preview["refund"])
            )
        else:
            messages.warning(
                request,
                "已取消「{}」的预约，已过免费取消期（{}），¥{} 不退还".format(
                    booking.pet.name, booking.cancel_deadline().strftime("%m-%d %H:%M"), preview["fee"]
                ),
            )

    return redirect("portal_bookings")
