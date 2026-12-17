"""主流程冒烟测试（57 项）：认证、页面渲染、统一 JSON、表单校验、Excel 导入导出、三重上限。

特点：不启服务器，直接用 django.test.Client 在内存里发请求；
会真的往库里写测试数据，并在测后清理（房间/预约等临时记录）。
用法：在 petcare 目录执行  ..\\.venv\\Scripts\\python.exe scripts\\smoke_test.py
"""

import io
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

from django.contrib.auth import get_user_model  # noqa: E402
from django.test import Client  # noqa: E402
from django.utils import timezone  # noqa: E402
from openpyxl import Workbook, load_workbook  # noqa: E402

from archive.models import Owner, Pet, Room, ServiceType  # noqa: E402
from booking.models import Booking  # noqa: E402

PASSED, FAILED = [], []


def check(name, ok, detail=""):
    (PASSED if ok else FAILED).append(name)
    print(("PASS " if ok else "FAIL ") + name + (("  -> " + str(detail)) if detail and not ok else ""))


def make_phone(seq):
    return "138" + "0000" + "{:04d}".format(seq)


def main():
    User = get_user_model()
    if not User.objects.filter(username="staff").exists():
        u = User.objects.create_user("staff", password="petcare123", is_staff=True)
    else:
        u = User.objects.get(username="staff")

    c = Client()

    r = c.get("/pets/")
    check("未登录访问业务页被拦截", r.status_code == 302 and "/login/" in r["Location"], r.status_code)

    check("登录页可访问", c.get("/login/").status_code == 200)

    r = c.get("/captcha/")
    check("验证码图片返回 PNG", r.status_code == 200 and "image/png" in r["Content-Type"])

    code = c.session.get("captcha_code")
    check("验证码写入 session", bool(code), code)

    check("客户查询页无需登录即可打开", c.get("/query/").status_code == 200)
    demo_phone = "138" + "0000" + "0001"
    r = c.post("/api/public/query/", {"phone": demo_phone, "pet_name": "团子"})
    body = r.json()
    check("客户查询命中自家宠物",
          body["status"] is True and body["data"]["pet"]["name"] == "团子" and len(body["data"]["records"]) > 0, body)
    r = c.post("/api/public/query/", {"phone": demo_phone, "pet_name": "查无此宠"})
    check("客户查询无匹配时给出提示", r.json()["status"] is False, r.json())
    r = c.post("/api/public/query/", {"phone": "1380000", "pet_name": "团子"})
    check("客户查询手机号格式错误被拦截", r.json()["status"] is False and "phone" in r.json()["error"], r.json())

    r = c.post("/login/", {"username": "staff", "password": "wrong-password", "captcha": code or ""})
    check("密码错误被拒绝", r.status_code == 200 and "用户名或密码错误" in r.content.decode())

    c.get("/captcha/")
    code = c.session.get("captcha_code")
    r = c.post("/login/", {"username": "staff", "password": "petcare123", "captcha": code or ""})
    check("正确账号密码登录成功", r.status_code == 302, r.status_code)

    for url in ["/", "/pets/", "/owners/", "/rooms/", "/services/", "/bookings/", "/stats/"]:
        check("页面可访问 " + url, c.get(url).status_code == 200)

    apis = [
        "/api/owners/", "/api/owners/options/", "/api/pets/", "/api/rooms/", "/api/services/",
        "/api/bookings/", "/api/bookings/options/",
        "/api/stats/monthly/", "/api/stats/species/", "/api/stats/services/", "/api/stats/status/",
    ]
    for url in apis:
        r = c.get(url)
        body = r.json() if r.status_code == 200 else {}
        check("接口返回统一 JSON " + url, r.status_code == 200 and body.get("status") is True, r.status_code)

    monthly = c.get("/api/stats/monthly/").json()["data"]
    check("月度统计返回 6 个月", len(monthly["labels"]) == 6, monthly)

    # 表单校验：空手机号 / 非法手机号
    r = c.post("/api/owners/save/", {"name": "测试主人", "phone": "", "address": ""})
    body = r.json()
    check("空手机号返回字段级错误", body["status"] is False and "phone" in body["error"], body)

    bad_phone = "123"
    r = c.post("/api/owners/save/", {"name": "测试主人", "phone": bad_phone, "address": ""})
    check("手机号格式错误被拦截", r.json()["status"] is False, r.json())

    # 新增主人
    new_phone = make_phone(9999)
    Owner.objects.filter(phone=new_phone).delete()
    r = c.post("/api/owners/save/", {"name": "测试主人", "phone": new_phone, "address": "测试地址"})
    body = r.json()
    check("新增主人成功", body["status"] is True, body)
    owner_id = body["data"]["id"] if body["status"] else None

    # 新增宠物
    if owner_id:
        r = c.post("/api/pets/save/", {
            "owner": owner_id, "name": "冒烟测试犬", "species": "dog",
            "breed": "拉布拉多", "birthday": "2024-05-01", "weight": "15.5", "note": "自动化测试",
        })
        body = r.json()
        check("新增宠物成功", body["status"] is True, body)
        pet_id = body["data"]["id"] if body["status"] else None
    else:
        pet_id = None

    # 预约：日期非法
    service = ServiceType.objects.filter(unit="day").first()
    room = Room.objects.first()
    if pet_id and service:
        today = timezone.localdate()
        bad_start = (today + timedelta(days=3)).isoformat()
        bad_end = (today + timedelta(days=1)).isoformat()
        r = c.post("/api/bookings/save/", {
            "pet": pet_id, "room": room.id if room else "", "service": service.id,
            "check_in": bad_start, "check_out": bad_end, "status": "pending",
        })
        body = r.json()
        check("离店早于入住被拦截", body["status"] is False and "check_out" in body["error"], body)

        good_start = (today + timedelta(days=1)).isoformat()
        good_end = (today + timedelta(days=4)).isoformat()
        r = c.post("/api/bookings/save/", {
            "pet": pet_id, "room": room.id if room else "", "service": service.id,
            "check_in": good_start, "check_out": good_end, "status": "pending",
        })
        body = r.json()
        expect_days, expect_amount = 3, float(service.price) * 3
        check("新增预约成功", body["status"] is True, body)
        if body["status"]:
            check("天数自动计算为 3", body["data"]["days"] == expect_days, body["data"])
            check("金额自动计算", abs(float(body["data"]["amount"]) - expect_amount) < 0.01, body["data"])
            booking_id = body["data"]["id"]
            booking = Booking.objects.get(pk=booking_id)
            check("经办人自动关联登录用户", booking.created_by_id == u.id, booking.created_by_id)

            # 重复时间段再建一条，应被拦截
            r = c.post("/api/bookings/save/", {
                "pet": pet_id, "room": room.id if room else "", "service": service.id,
                "check_in": good_start, "check_out": good_end, "status": "pending",
            })
            check("同一宠物时间段重叠被拦截", r.json()["status"] is False, r.json())

            # 状态流转
            r = c.post("/api/bookings/{}/status/".format(booking_id), {"status": "staying"})
            check("状态变更为在住", r.json()["status"] is True and r.json()["data"]["status"] == "staying", r.json())

    # Excel 导入
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(["主人姓名", "手机号", "宠物名", "物种", "品种", "体重", "备注"])
    imp_phone = make_phone(8888)
    Owner.objects.filter(phone=imp_phone).delete()
    sheet.append(["导入主人", imp_phone, "导入宠物A", "猫", "美短", 3.2, "导入测试"])
    sheet.append(["导入主人", imp_phone, "导入宠物A", "猫", "美短", 3.2, "重复行"])
    buffer = io.BytesIO()
    workbook.save(buffer)
    buffer.seek(0)
    buffer.name = "import_test.xlsx"
    r = c.post("/api/pets/import/", {"file": buffer})
    body = r.json()
    check("Excel 导入接口成功", body["status"] is True, body)
    if body["status"]:
        check("导入新增 1 条、跳过重复 1 条",
              body["data"]["created"] == 1 and body["data"]["skipped"] == 1, body["data"])

    # 模板不再提供下载接口，固定落在项目目录，由「打开模板」按钮直接调起 Excel
    from archive.views import fixed_template_path

    template_path = fixed_template_path()
    check("导入模板已固定在项目目录", template_path.exists(), str(template_path))

    # 客户住址一览导出
    r = c.get("/api/owners/address-export/?scope=all")
    check("住址一览导出返回 xlsx",
          r.status_code == 200 and "spreadsheetml" in r["Content-Type"], r["Content-Type"])

    header, names = [], []
    if r.status_code == 200:
        sheet = load_workbook(io.BytesIO(r.content)).active
        header = [cell.value for cell in sheet[1]]
        names = [sheet.cell(row=row, column=1).value for row in range(2, sheet.max_row + 1)]
    check("导出表头含姓名/手机号/住址/接送次数",
          header[:3] == ["主人姓名", "手机号", "住址"] and "宠物接送次数" in header, header)
    check("导出内容含演示主人王芳", "王芳" in names, names)

    r = c.get("/api/owners/address-export/?scope=missing")
    check("按缺住址筛选导出成功", r.status_code == 200, r.status_code)
    if r.status_code == 200:
        sheet = load_workbook(io.BytesIO(r.content)).active
        addresses = [sheet.cell(row=row, column=3).value for row in range(2, sheet.max_row + 1)]
        check("缺住址名单里地址列均为空", all(not value for value in addresses), addresses)

    # 搜索 + 分页
    r = c.get("/api/pets/?q=冒烟")
    body = r.json()
    check("搜索命中导入/冒烟记录", body["status"] is True and body["data"]["page"]["total"] >= 1, body["data"]["page"])
    check("分页元信息含省略号页码结构", "page_range" in body["data"]["page"], body["data"]["page"])

    # 门店规模上限：房间数 + 全店床位
    from django.conf import settings as dj_settings

    room_before = Room.objects.count()
    r = c.post("/api/rooms/save/", {"code": "T-CAP", "room_type": "cat", "capacity": "99"})
    check("单间容量超过全店床位上限被拦截",
          r.json()["status"] is False and "capacity" in r.json()["error"], r.json())

    created_rooms = []
    while Room.objects.count() < dj_settings.MAX_ROOM_COUNT:
        code = "T" + str(Room.objects.count())
        res_room = c.post("/api/rooms/save/", {"code": code, "room_type": "cat", "capacity": "1"})
        if not res_room.json()["status"]:
            break
        created_rooms.append(res_room.json()["data"]["id"])

    r = c.post("/api/rooms/save/", {"code": "T-OVER", "room_type": "cat", "capacity": "1"})
    check("房间数达上限后新增被拦截", r.json()["status"] is False, r.json())

    for pk in created_rooms:
        c.post("/api/rooms/" + str(pk) + "/delete/")
    check("清理测试房间后房间数量复原", Room.objects.count() == room_before, Room.objects.count())

    # 预约总量上限：把上限临时压到当前占用值，新增应被拦截
    from booking.capacity import booking_capacity

    original_limit = dj_settings.MAX_ACTIVE_BOOKINGS
    current_used = booking_capacity()["used"]
    dj_settings.MAX_ACTIVE_BOOKINGS = current_used

    if pet_id and service:
        future_in = (today + timedelta(days=20)).isoformat()
        future_out = (today + timedelta(days=22)).isoformat()
        r = c.post("/api/bookings/save/", {
            "pet": pet_id, "room": room.id if room else "", "service": service.id,
            "check_in": future_in, "check_out": future_out, "status": "pending",
        })
        body = r.json()
        check("未完成预约达上限后开单被拦截",
              body["status"] is False and "上限" in str(body["error"]), body)

    dj_settings.MAX_ACTIVE_BOOKINGS = original_limit
    check("恢复上限后不再满额", booking_capacity()["full"] is False, booking_capacity())

    # 房间占用按日期统计：跨日期不叠加，任何一天都不该超过容量
    today_iso = today.isoformat()
    r = c.get("/api/rooms/?d=" + today_iso)
    body = r.json()
    check("房间占用可按日期查询",
          body["status"] is True and body["data"]["limits"]["selected"] == today_iso,
          body.get("data", {}).get("limits"))

    offenders = []
    for offset in (0, 1, 2, 3, 10):
        day = (today + timedelta(days=offset)).isoformat()
        items = c.get("/api/rooms/?d=" + day).json()["data"]["items"]
        for item in items:
            if item["occupancy"] > item["capacity"]:
                offenders.append((day, item["code"], item["occupancy"], item["capacity"]))
    check("任何一天的房间占用都不超过容量", not offenders, offenders)

    # 清理
    Booking.objects.filter(pet__name__in=["冒烟测试犬", "导入宠物A"]).delete()
    Pet.objects.filter(name__in=["冒烟测试犬", "导入宠物A"]).delete()
    Owner.objects.filter(phone__in=[make_phone(9999), make_phone(8888)]).delete()

    print("\n==== 汇总 ====")
    print("通过 {} 项，失败 {} 项".format(len(PASSED), len(FAILED)))
    if FAILED:
        print("失败项：", FAILED)
    return 0 if not FAILED else 1


if __name__ == "__main__":
    sys.exit(main())
