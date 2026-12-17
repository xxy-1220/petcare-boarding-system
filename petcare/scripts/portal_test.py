"""客户中心端到端测试（51 项）：注册与老客户绑定、登录、宠物、预约、房位、取消政策、角色隔离。

重点覆盖"业务规则"而不是"页面是否能开"：预约总量上限、同宠物时段重叠、
免费取消/超时扣款/未到店不退款都在这里断言。
测完会清理临时账号与预约，并恢复被测的演示单状态。
"""

import os
import sys
from datetime import timedelta

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "petcare.settings")

import django  # noqa: E402

django.setup()

from django.conf import settings  # noqa: E402

settings.ALLOWED_HOSTS = list(settings.ALLOWED_HOSTS) + ["testserver"]

from django.test.utils import setup_test_environment  # noqa: E402

setup_test_environment()

from django.contrib.auth import get_user_model  # noqa: E402
from django.test import Client  # noqa: E402
from django.utils import timezone  # noqa: E402

from archive.models import Owner, Pet, ServiceType  # noqa: E402
from booking.models import Booking  # noqa: E402

PASSED, FAILED = [], []


def check(title, cond, detail=None):
    if cond:
        PASSED.append(title)
        print("PASS", title)
    else:
        FAILED.append(title)
        print("FAIL", title, "|", detail)


def cleanup():
    """清掉上次测试残留，保证可重复运行。"""
    from core.models import StaffNotice

    User = get_user_model()
    User.objects.filter(username__in=["testcustomer", "zhaomin_test"]).delete()
    StaffNotice.objects.filter(title__contains="小测").delete()
    owner = Owner.objects.filter(phone="13900001234").first()
    if owner is not None:
        Booking.objects.filter(pet__owner=owner).delete()
        Pet.objects.filter(owner=owner).delete()
        owner.delete()


def main():
    User = get_user_model()
    cleanup()

    from core.models import StaffNotice

    # 记录测试前的未读提醒，测试会执行「全部标为已读」，结束后恢复，避免影响演示数据
    baseline_unread = list(StaffNotice.objects.filter(is_read=False).values_list("pk", flat=True))

    today = timezone.localdate()
    check_in = today + timedelta(days=30)
    check_out = check_in + timedelta(days=3)

    # ---------- 未登录 ----------
    anon = Client()
    r = anon.get("/portal/")
    check("未登录访问客户中心跳客户登录页",
          r.status_code == 302 and "/portal/login/" in r["Location"], r.get("Location"))
    r = anon.get("/portal/pets/")
    check("未登录访问我的宠物同样跳客户登录", r.status_code == 302 and "/portal/login/" in r["Location"], r.get("Location"))

    # ---------- 注册 ----------
    newbie = Client()
    r = newbie.post("/portal/register/", {
        "username": "testcustomer", "password": "test123456", "password2": "test123456",
        "name": "测试客户", "phone": "13900001234", "address": "成都市高新区测试路 1 号", "pet_name": "",
    })
    check("新手机号注册成功后直接进客户中心", r.status_code == 302 and r["Location"] == "/portal/", r.status_code)

    user = User.objects.filter(username="testcustomer").first()
    check("注册后创建了客户账号", user is not None)
    owner = getattr(user, "owner_profile", None) if user else None
    check("注册后自动绑定主人档案", owner is not None and owner.phone == "13900001234",
          owner.phone if owner else None)
    check("注册时填写的住址写入主人档案",
          owner is not None and owner.address == "成都市高新区测试路 1 号", owner.address if owner else None)

    probe = Client()
    r = probe.post("/portal/register/", {
        "username": "testcustomer", "password": "test123456", "password2": "test123456",
        "name": "重复账号", "phone": "13900002222", "pet_name": "",
    })
    check("重复登录账号注册被拒", r.status_code == 200, r.status_code)

    r = probe.post("/portal/register/", {
        "username": "dup_phone", "password": "test123456", "password2": "test123456",
        "name": "王芳", "phone": "13800000001", "pet_name": "团子",
    })
    check("已被占用的手机号注册被拒", r.status_code == 200 and "已注册" in r.content.decode(), r.status_code)

    r = probe.post("/portal/register/", {
        "username": "zhaomin2", "password": "test123456", "password2": "test123456",
        "name": "赵敏", "phone": "13800000003", "pet_name": "查无此宠",
    })
    check("老客户宠物名对不上时注册被拒", r.status_code == 200 and "没有这只宠物" in r.content.decode(), r.status_code)

    r = probe.post("/portal/register/", {
        "username": "zhaomin_test", "password": "test123456", "password2": "test123456",
        "name": "赵敏", "phone": "13800000003", "pet_name": "大黄",
    })
    check("老客户凭宠物名成功绑定原有档案",
          r.status_code == 302 and Owner.objects.filter(phone="13800000003", user__isnull=False).exists(),
          r.status_code)

    # ---------- 客户登录 ----------
    login_client = Client()
    login_client.get("/captcha/")
    code = login_client.session.get("captcha_code", "")
    r = login_client.post("/portal/login/", {
        "username": "testcustomer", "password": "test123456", "captcha": code,
    })
    check("客户凭账号密码 + 验证码登录成功",
          r.status_code == 302 and login_client.session.get("_auth_user_id") == str(user.id), r.status_code)

    bad = Client()
    bad.get("/captcha/")
    r = bad.post("/portal/login/", {
        "username": "testcustomer", "password": "wrong-pass", "captcha": bad.session.get("captcha_code", ""),
    })
    check("客户密码错误被拒", r.status_code == 200 and "账号或密码错误" in r.content.decode(), r.status_code)

    # ---------- 角色隔离 ----------
    guarded = Client()
    guarded.force_login(user)
    r = guarded.get("/pets/")
    check("客户访问店员后台被重定向回客户中心",
          r.status_code == 302 and r["Location"].startswith("/portal/"), r.get("Location"))

    staff = User.objects.get(username="staff")
    staff_client = Client()
    staff_client.force_login(staff)
    r = staff_client.get("/portal/")
    check("店员访问客户中心被重定向回后台", r.status_code == 302 and r["Location"] == "/", r.get("Location"))

    # ---------- 我的资料 ----------
    r = guarded.get("/portal/profile/")
    check("客户可查看我的资料（含手机号与住址）",
          r.status_code == 200 and owner.phone in r.content.decode() and "我的资料" in r.content.decode(),
          r.status_code)

    r = guarded.post("/portal/profile/", {"name": "测试客户改名", "address": "成都市武侯区新地址 9 号"})
    owner.refresh_from_db()
    check("客户可自助修改姓名与住址",
          r.status_code == 302 and owner.address == "成都市武侯区新地址 9 号" and owner.name == "测试客户改名",
          (owner.name, owner.address))

    # ---------- 我的宠物 ----------
    r = guarded.post("/portal/pets/", {
        "action": "save", "name": "小测", "species": "cat", "breed": "英短",
        "weight": "4.00", "note": "测试用",
    })
    pet = Pet.objects.filter(owner=owner, name="小测").first() if owner else None
    check("客户可自助新增宠物", r.status_code == 302 and pet is not None, r.status_code)

    r = guarded.get("/portal/booking/")
    check("预约页显示该时段房位", r.status_code == 200 and "该时段房位" in r.content.decode(), r.status_code)

    r = guarded.post("/portal/pets/", {
        "action": "save", "name": "小测", "species": "cat", "breed": "重复", "weight": "4.00",
    })
    check("同主人同名宠物被拦截", r.status_code == 200, r.status_code)

    # ---------- 新建预约 ----------
    service = ServiceType.objects.filter(name="标准寄养").first()

    from django.conf import settings as dj_settings
    from booking.capacity import booking_capacity

    booking_page = guarded.get("/portal/booking/")
    check("预约页显示本店预约容量",
          "本店预约容量" in booking_page.content.decode(), booking_page.status_code)

    limit_backup = dj_settings.MAX_ACTIVE_BOOKINGS
    dj_settings.MAX_ACTIVE_BOOKINGS = booking_capacity()["used"]
    blocked_in = (today + timedelta(days=60)).isoformat()
    blocked_out = (today + timedelta(days=63)).isoformat()
    r = guarded.post("/portal/booking/", {
        "pet": pet.id, "service": service.id, "check_in": blocked_in, "check_out": blocked_out,
    })
    created = Booking.objects.filter(pet=pet, check_in=blocked_in).exists()
    check("达上限时客户提交被拦下", r.status_code == 302 and not created, (r.status_code, created))
    dj_settings.MAX_ACTIVE_BOOKINGS = limit_backup

    r = guarded.post("/portal/booking/", {
        "pet": pet.id, "service": service.id,
        "check_in": check_in.isoformat(), "check_out": check_out.isoformat(),
    })
    booking = Booking.objects.filter(pet=pet).first() if pet else None
    check("客户预约提交成功", r.status_code == 302 and booking is not None, r.status_code)
    check("预约自动分配到空闲房间", booking is not None and booking.room is not None,
          booking.room if booking else None)
    check("预约金额按天自动计算（80×3）", booking is not None and str(booking.amount) == "240.00",
          booking.amount if booking else None)
    check("预约初始状态为待入住", booking is not None and booking.status == "pending",
          booking.status if booking else None)

    notice = StaffNotice.objects.filter(kind="booking", title__contains="小测").first()
    check("客户预约后生成店员站内提醒",
          notice is not None and notice.is_read is False and "13900001234" in notice.content, notice)

    staff_home = staff_client.get("/")
    check("店员首页出现客户待确认提醒",
          staff_home.status_code == 200 and "客户自助预约" in staff_home.content.decode(), staff_home.status_code)

    r = staff_client.get("/api/bookings/?status=pending&source=customer")
    body = r.json()
    check("店员可按来源筛出客户待确认预约",
          body["status"] and any(item["pet_name"] == "小测" for item in body["data"]["items"]), body)

    r = guarded.get(f"/portal/api/availability/?check_in={check_in}&check_out={check_out}")
    body = r.json()
    check("房位接口返回三类房型余位",
          body["status"] and len(body["data"]["rooms"]) == 3 and body["data"]["total"] > 0, body)

    home = guarded.get("/portal/")
    check("客户主页展示房位余量", "房位余量" in home.content.decode(), home.status_code)

    future_home = guarded.get(f"/portal/?d={check_in.isoformat()}")
    check("客户主页可按日期查看房位",
          future_home.status_code == 200 and check_in.isoformat() in future_home.content.decode(),
          future_home.status_code)

    today_avail = guarded.get(
        f"/portal/api/availability/?check_in={today.isoformat()}&check_out={(today + timedelta(days=1)).isoformat()}"
    ).json()["data"]
    booked_avail = guarded.get(
        f"/portal/api/availability/?check_in={check_in.isoformat()}&check_out={check_out.isoformat()}"
    ).json()["data"]
    cat_today = [r for r in today_avail["rooms"] if r["type"] == "cat"][0]
    cat_booked = [r for r in booked_avail["rooms"] if r["type"] == "cat"][0]
    check("预约日期那天猫舍余位比今天少 1",
          cat_booked["remaining"] == cat_today["remaining"] - 1,
          (cat_today, cat_booked))

    r = guarded.post("/portal/booking/", {
        "pet": pet.id, "service": service.id,
        "check_in": check_in.isoformat(), "check_out": check_out.isoformat(),
    })
    check("同一宠物同时间段重复预约被拦截", r.status_code == 200, r.status_code)

    # ---------- 我的预约 / 取消 ----------
    r = guarded.get("/portal/bookings/")
    check("客户可查看自己的预约列表",
          r.status_code == 200 and booking is not None and booking in r.context["bookings"], r.status_code)

    r = guarded.post(f"/portal/bookings/{booking.id}/cancel/")
    booking.refresh_from_db()
    check("客户可取消待入住预约", r.status_code == 302 and booking.status == "cancelled", booking.status)

    r = guarded.post(f"/portal/bookings/{booking.id}/cancel/")
    booking.refresh_from_db()
    check("已取消的预约不能重复取消", booking.status == "cancelled", booking.status)

    cancel_notice = StaffNotice.objects.filter(kind="cancel", title__contains="小测").first()
    check("客户取消后生成取消提醒", cancel_notice is not None and cancel_notice.is_read is False, cancel_notice)

    # ---------- 店员消息提醒页 ----------
    r = staff_client.get("/notices/")
    page = r.content.decode()
    check("店员可打开消息提醒页并看到未读",
          r.status_code == 200 and "未读" in page and "客户取消预约" in page, r.status_code)

    unread_before = StaffNotice.objects.filter(is_read=False).count()
    target = StaffNotice.objects.filter(is_read=False).first()
    r = staff_client.post(f"/notices/{target.pk}/read/")
    unread_after = StaffNotice.objects.filter(is_read=False).count()
    check("标记单条已读后未读数减一",
          r.status_code == 302 and unread_after == unread_before - 1, (unread_before, unread_after))

    r = staff_client.post("/notices/read-all/")
    check("全部标为已读后未读清零",
          r.status_code == 302 and StaffNotice.objects.filter(is_read=False).count() == 0,
          StaffNotice.objects.filter(is_read=False).count())

    home = staff_client.get("/")
    check("清空未读后侧边栏角标归零", home.context["unread_notice_count"] == 0, home.status_code)

    # ---------- 取消政策：免费窗口 / 超时取消 / 未到店 ----------
    booking.refresh_from_db()
    check("准时取消记录为免费取消",
          booking.cancel_type == "free" and str(booking.refund_amount) == "240.00"
          and str(booking.cancel_fee) == "0.00",
          (booking.cancel_type, booking.refund_amount, booking.cancel_fee))
    check("取消时间写入记录", booking.cancelled_at is not None, booking.cancelled_at)

    # 明天的单：免费窗口在今天 0 点就关了 → 此刻取消属于超时
    late_booking = Booking.objects.create(
        pet=pet, service=service,
        check_in=today + timedelta(days=1), check_out=today + timedelta(days=3),
    )
    from booking.policies import cancel_preview

    preview = cancel_preview(late_booking)
    check("入住前一天的预约此刻已过免费取消期", preview["free"] is False, preview)

    r = guarded.get("/portal/bookings/")
    page = r.content.decode()
    check("我的预约页显示免费取消截止时间",
          r.status_code == 200 and "免费取消截止" in page, r.status_code)
    check("超时预约在列表里标注取消不退款", "取消不退款" in page, r.status_code)

    r = guarded.post(f"/portal/bookings/{late_booking.id}/cancel/")
    late_booking.refresh_from_db()
    check("超时取消后状态为已取消", late_booking.status == "cancelled", late_booking.status)
    check("超时取消标记为 late 且一分不退",
          late_booking.cancel_type == "late" and str(late_booking.refund_amount) == "0.00"
          and str(late_booking.cancel_fee) == str(late_booking.amount),
          (late_booking.cancel_type, late_booking.refund_amount, late_booking.cancel_fee, late_booking.amount))

    # 到期没来：造一条昨天该入住、仍挂着待入住的单，用管理命令标记未到店
    from io import StringIO

    from django.core.management import call_command

    zombie = Booking.objects.create(
        pet=pet, service=service,
        check_in=today - timedelta(days=2), check_out=today - timedelta(days=1),
    )
    # 命令是全库批量的，会顺带标记库里其他过期单；先记下标，测完恢复，别污染演示数据
    other_stale = list(
        Booking.objects.filter(status="pending", check_in__lt=today)
        .exclude(pk=zombie.pk)
        .values_list("pk", flat=True)
    )
    out = StringIO()
    call_command("mark_no_show", stdout=out)
    zombie.refresh_from_db()
    check("到期未到的预约被标记为未到店", zombie.status == "no_show", zombie.status)
    check("未到店不退款且全额计扣",
          str(zombie.refund_amount) == "0.00" and str(zombie.cancel_fee) == str(zombie.amount),
          (zombie.refund_amount, zombie.cancel_fee, zombie.amount))
    check("未到店的单不再占用预约额度", zombie not in Booking.active_queryset(), zombie.status)

    Booking.objects.filter(pk__in=other_stale).update(
        status="pending", cancel_type="", refund_amount=0, cancel_fee=0, cancelled_at=None
    )

    # ---------- 收尾 ----------
    print("\n==== 客户中心汇总 ====")
    print(f"通过 {len(PASSED)} 项，失败 {len(FAILED)} 项")
    if FAILED:
        for title in FAILED:
            print("  - 未通过：", title)

    StaffNotice.objects.filter(pk__in=baseline_unread).update(is_read=False)
    cleanup()
    return 0 if not FAILED else 1


if __name__ == "__main__":
    sys.exit(main())
