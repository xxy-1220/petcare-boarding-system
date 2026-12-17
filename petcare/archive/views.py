"""档案管理视图：主人 / 宠物 / 房间 / 服务项目 四个模块的 CRUD 接口 + 两个 Excel 导出。

统一套路（4 个模块完全同构）：
- *_list：关键字搜索 + 分页，返回统一 JSON
- *_save：新增/修改合一（pk 为 None 就是新增），表单校验失败返回字段级错误
- *_delete：删除，外键被引用（PROTECT）时返回友好提示
"""

import os
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import quote

from django.conf import settings
from django.db.models import ProtectedError, Q, Sum
from django.http import HttpResponse
from django.shortcuts import render
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.datavalidation import DataValidation

from core.pagination import paginate
from core.responses import fail, form_errors, ok

from .forms import OwnerForm, PetForm, RoomForm, ServiceTypeForm
from .importers import import_pets
from .models import Owner, Pet, Room, ServiceType


# ---------- 导入模板（固定落点，便于答辩直接取用） ----------
TEMPLATE_FILENAME = "宠物批量导入.xlsx"


def fixed_template_path():
    """模板的固定保存位置 = 项目根目录（桌面\宠物寄养\宠物批量导入.xlsx）。

    为什么不用浏览器下载目录：浏览器下载到哪由浏览器决定，网页管不了；
    而服务端和浏览器在同一台机器上，所以直接让服务端把文件写到项目目录，
    页面再把这个绝对路径显示出来，答辩时照路径选文件即可。
    """
    return Path(settings.BASE_DIR).parent / TEMPLATE_FILENAME


def _build_template_workbook():
    """生成导入模板工作簿：表头 + 可填区 + 填写说明页 + 三条数据验证。"""
    wb = Workbook()
    ws = wb.active
    ws.title = "宠物导入"

    headers = ["主人姓名", "手机号", "宠物名", "物种", "品种", "体重", "备注"]
    widths = [14, 17, 13, 10, 15, 10, 34]
    for col, name in enumerate(headers, start=1):
        cell = ws.cell(row=1, column=col, value=name)
        cell.font = Font(bold=True, color="FFFFFF", size=11)
        cell.fill = PatternFill("solid", fgColor="2F6F4F")
        cell.alignment = Alignment(horizontal="center", vertical="center")
    for col, width in enumerate(widths, start=1):
        ws.column_dimensions[chr(64 + col)].width = width
    ws.row_dimensions[1].height = 24
    ws.freeze_panes = "A2"  # 冻结表头

    # 预留 30 行填写区并画浅边框
    thin = Side(style="thin", color="D0D7DE")
    for row in range(2, 32):
        for col in range(1, 8):
            cell = ws.cell(row=row, column=col)
            cell.border = Border(left=thin, right=thin, top=thin, bottom=thin)
            if col == 2:
                cell.number_format = "@"  # 手机号按文本存，避免变科学计数法

    # 物种下拉：必须 showErrorMessage=True + errorStyle="stop" 才真的拦住手动输入
    dv = DataValidation(type="list", formula1='"猫,狗"', allow_blank=True, showDropDown=False)
    dv.showErrorMessage = True
    dv.errorStyle = "stop"
    dv.error = "物种只能填 猫 或 狗"
    dv.errorTitle = "填写有误"
    dv.showInputMessage = True
    dv.prompt = "请选择 猫 或 狗"
    dv.promptTitle = "物种"
    ws.add_data_validation(dv)
    dv.add("D2:D100")

    # 手机号：11 位
    phone_dv = DataValidation(type="textLength", operator="equal", formula1="11", allow_blank=True)
    phone_dv.showErrorMessage = True
    phone_dv.errorStyle = "stop"
    phone_dv.error = "手机号必须是 11 位，例如 13800138000"
    phone_dv.errorTitle = "手机号格式"
    phone_dv.showInputMessage = True
    phone_dv.prompt = "填 11 位手机号"
    phone_dv.promptTitle = "手机号"
    ws.add_data_validation(phone_dv)
    phone_dv.add("B2:B100")

    # 体重：数字且 >= 0
    weight_dv = DataValidation(type="decimal", operator="greaterThanOrEqual", formula1="0", allow_blank=True)
    weight_dv.showErrorMessage = True
    weight_dv.errorStyle = "stop"
    weight_dv.error = "体重只能填数字，不要带 kg，例如 4.5"
    weight_dv.errorTitle = "体重格式"
    ws.add_data_validation(weight_dv)
    weight_dv.add("F2:F100")

    # 第二张表：说明页（导入时只读第一个工作表，这页不会被当数据）
    guide = wb.create_sheet("填写说明")
    guide.column_dimensions["A"].width = 96
    lines = [
        ("【填写说明】宠物档案批量导入", True),
        ("", False),
        ("1. 只改「宠物导入」这张表，第一行表头不要动。", False),
        ("2. 必填三列：主人姓名、手机号、宠物名。", False),
        ("3. 手机号必须是 11 位、以 1 开头的中国大陆号码。", False),
        ("4. 物种只填「猫」或「狗」（D 列有下拉，其他值会被拒绝）。", False),
        ("5. 体重填纯数字，不要带 kg，例如 4.5；没称可以不填。", False),
        ("6. 同一家有两只宠物：填两行，主人姓名和手机号重复填即可。", False),
        ("7. 同一主人名下宠物重名的行会被自动跳过（不算失败）。", False),
        ("8. 单行填错只跳过这一行，其余正常导入，页面会列出出错行号。", False),
        ("9. 空行会被自动忽略，可以放心留白。", False),
        ("10. 品种最多 30 字、备注最多 200 字，超长会截断而不是报错。", False),
        ("", False),
        ("【示例格式】（照着填即可）", True),
        ("主人姓名    手机号          宠物名    物种    品种    体重    备注", True),
        ("张三        13800138000    团子      猫      布偶    4.5     怕生，需单独房间", False),
        ("李四        13900139000    豆豆      狗      柯基    12      每天遛两次", False),
    ]
    for index, (text, bold) in enumerate(lines, start=1):
        cell = guide.cell(row=index, column=1, value=text)
        cell.font = Font(bold=bold, size=12 if bold else 10)

    return wb


# ---------- 页面 ----------
# 4 个页面视图只负责吐出空壳 HTML，数据全靠前端 Ajax 再拉接口
def owners_page(request):
    return render(request, "owners.html")


def pets_page(request):
    # 把模板固定路径传给页面：弹窗里直接显示"文件已存在这里"，不用去下载目录翻
    return render(request, "pets.html", {"template_path": str(fixed_template_path())})


def rooms_page(request):
    return render(request, "rooms.html")


def services_page(request):
    return render(request, "services.html")


# ---------- 主人 ----------
def owner_list(request):
    """主人列表：支持按姓名/手机号模糊搜索，分页返回。"""
    keyword = request.GET.get("q", "").strip()
    queryset = Owner.objects.all()
    if keyword:
        # Q 对象做"或"查询：姓名包含 或 手机号包含
        queryset = queryset.filter(Q(name__icontains=keyword) | Q(phone__icontains=keyword))
    objects, meta = paginate(queryset.order_by("-id"), request.GET.get("page", 1))
    # 手动组装字典而不是序列化模型：字段可裁剪，也避免把 user_id 之类的内部字段暴露给前端
    items = [
        {
            "id": obj.id,
            "name": obj.name,
            "phone": obj.phone,
            "address": obj.address,
            "pet_count": obj.pets.count(),  # 关联计数，前端列表直接显示"名下几只宠物"
            "created_at": obj.created_at.strftime("%Y-%m-%d"),
        }
        for obj in objects
    ]
    return ok({"items": items, "page": meta})


def owner_save(request, pk=None):
    """主人新增/修改：pk 为空即新增，有 pk 即改那条（找不到返回 404 语义的失败）。"""
    instance = None
    if pk is not None:
        instance = Owner.objects.filter(pk=pk).first()
        if instance is None:
            return fail({"__all__": ["该记录不存在或已被删除"]})

    form = OwnerForm(request.POST, instance=instance)
    if form.is_valid():
        obj = form.save()
        return ok({"id": obj.id, "name": obj.name})
    # form_errors 把 Django 的 ValidationError 转成 {字段: [消息]}，前端按字段高亮
    return fail(form_errors(form))


def owner_options(request):
    """主人下拉选项：给"新增宠物"表单选主人用。"""
    data = [{"id": obj.id, "name": obj.name, "phone": obj.phone} for obj in Owner.objects.order_by("name")]
    return ok({"items": data})


def owner_delete(request, pk):
    """删除主人：名下宠物被预约引用时会抛 ProtectedError（外键 PROTECT），此时拒绝删除。"""
    obj = Owner.objects.filter(pk=pk).first()
    if obj is None:
        return fail({"__all__": ["该记录不存在或已被删除"]})
    try:
        obj.delete()
    except ProtectedError:
        return fail({"__all__": ["该主人名下宠物已被预约引用，请先处理相关预约"]})
    return ok({"id": pk})


# 判断"用过接送服务"的关键字：服务名里含"接送"即可
PICKUP_KEYWORD = "接送"
ADDRESS_HEADERS = [
    "主人姓名", "手机号", "住址", "名下宠物", "宠物数", "宠物接送次数", "最近接送入住日", "备注",
]


def owner_address_export(request):
    """导出客户住址一览，方便门店安排上门接送。

    scope=all 全部客户；pickup 只要用过「宠物接送」的客户；missing 只要住址为空的客户。
    用 openpyxl 现场生成 xlsx 并直接写进 HttpResponse，不落地临时文件。
    """
    from booking.models import Booking  # 局部导入：避免 archive 顶层就依赖 booking（减少循环导入风险）

    scope = (request.GET.get("scope") or "all").strip().lower()
    if scope not in ("all", "pickup", "missing"):
        scope = "all"  # 非法参数一律按 all 处理，不报错

    queryset = Owner.objects.all().order_by("name")
    if scope == "missing":
        # 住址为空串或 NULL 的客户
        queryset = queryset.filter(Q(address="") | Q(address__isnull=True))

    rows = []
    for owner in queryset.prefetch_related("pets"):  # prefetch_related：一次查出宠物，避免 N+1
        pets = [pet.name for pet in owner.pets.all()]
        pickup_qs = Booking.objects.filter(
            pet__owner=owner, service__name__icontains=PICKUP_KEYWORD
        ).exclude(status="cancelled")  # 取消的单不算用过接送
        pickup_count = pickup_qs.count()
        last_pickup = pickup_qs.order_by("-check_in").values_list("check_in", flat=True).first()

        if scope == "pickup" and pickup_count == 0:
            continue  # pickup 视角只保留真正用过的客户

        rows.append(
            [
                owner.name,
                owner.phone,
                owner.address or "",
                "、".join(pets) or "（无）",
                len(pets),
                pickup_count,
                last_pickup.strftime("%Y-%m-%d") if last_pickup else "",
                "住址缺失，接送前需补全" if not owner.address else "",
            ]
        )

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "客户住址一览"
    sheet.append(ADDRESS_HEADERS)
    for row in rows:
        sheet.append(row)

    # 表头样式：白字 + 品牌绿底
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="2F6F4F")

    widths = [12, 15, 34, 24, 8, 14, 16, 26]
    for index, width in enumerate(widths, start=1):
        sheet.column_dimensions[chr(64 + index)].width = width  # 64=chr('@')，1→A 列
    sheet.freeze_panes = "A2"  # 冻结表头，滚动时表头常驻

    response = HttpResponse(
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    today = timezone.localdate().strftime("%Y%m%d")
    # 中文文件名要两个参数：filename 给老客户端（ASCII 兜底），filename* 给现代浏览器（UTF-8）
    response["Content-Disposition"] = (
        'attachment; filename="owner_addresses_{}.xlsx"; filename*=UTF-8\'\'{}'.format(
            today, quote("客户住址一览_{}.xlsx".format(today))
        )
    )
    workbook.save(response)
    return response


# ---------- 宠物 ----------
def _species_display(value):
    """cat → 猫、dog → 狗，取模型里的 choices 映射。"""
    return dict(Pet.SPECIES_CHOICES).get(value, value)


def pet_list(request):
    """宠物列表：可按宠物名、主人名、主人手机号、品种模糊搜。"""
    keyword = request.GET.get("q", "").strip()
    queryset = Pet.objects.select_related("owner").all()  # 提前 join 主人表，省掉逐行查库
    if keyword:
        queryset = queryset.filter(
            Q(name__icontains=keyword)
            | Q(owner__name__icontains=keyword)
            | Q(owner__phone__icontains=keyword)
            | Q(breed__icontains=keyword)
        )
    objects, meta = paginate(queryset.order_by("-id"), request.GET.get("page", 1))
    items = [
        {
            "id": obj.id,
            "name": obj.name,
            "owner_id": obj.owner_id,
            "owner_name": obj.owner.name,
            "owner_phone": obj.owner.phone,
            "species": obj.species,
            "species_display": _species_display(obj.species),
            "breed": obj.breed,
            "birthday": obj.birthday.strftime("%Y-%m-%d") if obj.birthday else "",
            "weight": str(obj.weight) if obj.weight is not None else "",
            "photo": obj.photo.url if obj.photo else "",  # 没有照片就返回空串，前端显示占位图
            "note": obj.note,
        }
        for obj in objects
    ]
    return ok({"items": items, "page": meta})


def pet_save(request, pk=None):
    """宠物新增/修改：带文件上传（照片），所以要多传 request.FILES。"""
    instance = None
    if pk is not None:
        instance = Pet.objects.filter(pk=pk).first()
        if instance is None:
            return fail({"__all__": ["该记录不存在或已被删除"]})

    form = PetForm(request.POST, request.FILES, instance=instance)
    if form.is_valid():
        obj = form.save()
        return ok(
            {
                "id": obj.id,
                "name": obj.name,
                "photo": obj.photo.url if obj.photo else "",  # 回传新照片地址，前端立刻换图
            }
        )
    return fail(form_errors(form))


def pet_delete(request, pk):
    """删除宠物：被预约引用时不允许删。"""
    obj = Pet.objects.filter(pk=pk).first()
    if obj is None:
        return fail({"__all__": ["该记录不存在或已被删除"]})
    try:
        obj.delete()
    except ProtectedError:
        return fail({"__all__": ["该宠物已被预约引用，无法删除"]})
    return ok({"id": pk})


def pet_template_open(request):
    """直接在电脑上用 Excel 打开项目目录里那份模板（本地演示专用）。

    为什么不走"下载再打开"：浏览器下载出来的是**另一份副本**，
    你在副本里填完保存，项目目录那份当然还是空的 —— 这是两条不同的路径。
    所以这里让服务端直接调用系统默认程序打开固定路径的那个文件，
    填完保存写回的就是同一份，不存在"改了一份、另一份没变"的问题。
    """
    if request.method != "POST":
        return fail({"__all__": ["请使用 POST 请求"]})

    path = fixed_template_path()
    try:
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            _build_template_workbook().save(path)
        if not hasattr(os, "startfile"):
            return fail({"__all__": ["当前系统不支持自动打开，请手动打开该文件"]})
        os.startfile(str(path))  # Windows 专用：用默认程序（Excel/WPS）打开
        return ok({"path": str(path)})
    except OSError as exc:
        return fail({"__all__": [f"打开失败（文件可能正被占用）：{exc}"]})


def pet_import(request):
    """上传 Excel 批量导入宠物档案（解析细节在 importers.py）。

    三道前置校验：必须 POST、必须带 file、必须是 .xlsx。
    真正的逐行校验与去重交给 import_pets。
    """
    if request.method != "POST":
        return fail({"__all__": ["请使用 POST 上传文件"]})
    file_obj = request.FILES.get("file")
    if not file_obj:
        return fail({"__all__": ["请选择一个 Excel 文件（.xlsx）"]})
    if not file_obj.name.lower().endswith(".xlsx"):
        return fail({"__all__": ["只支持 .xlsx 格式"]})  # .xls 老格式 openpyxl 也读不了

    result = import_pets(file_obj)
    if result.get("fatal"):
        return fail({"__all__": [result["fatal"]]})
    return ok(result)


# ---------- 房间 ----------
def room_list(request):
    """房间列表：占用数按"选定那一天"统计，可传 ?d=YYYY-MM-DD 切日期。"""
    keyword = request.GET.get("q", "").strip()

    # 占用要按「某一天」看：不同日期的预约不能叠加，否则会出现 4/2 这种假满
    selected = timezone.localdate()
    raw_day = (request.GET.get("d") or "").strip()
    if raw_day:
        try:
            parsed = date.fromisoformat(raw_day)
        except ValueError:
            parsed = selected
        # 只允许查前后一年，防止手输 1900 年导致全表扫描
        if timezone.localdate() - timedelta(days=365) <= parsed <= timezone.localdate() + timedelta(days=365):
            selected = parsed

    queryset = Room.objects.all()
    if keyword:
        queryset = queryset.filter(Q(code__icontains=keyword) | Q(note__icontains=keyword))
    objects, meta = paginate(queryset.order_by("code"), request.GET.get("page", 1))
    items = [
        {
            "id": obj.id,
            "code": obj.code,
            "room_type": obj.room_type,
            "room_type_display": obj.get_room_type_display(),
            "capacity": obj.capacity,
            "occupancy": obj.occupancy_on(selected),  # 该日期的占床数（不是总占床数）
            "active_total": obj.active_total,          # 当前在住的占床数，用于另一列展示
            "is_occupied": obj.occupancy_on(selected) >= obj.capacity,  # 满房标记
            "note": obj.note,
        }
        for obj in objects
    ]
    # limits 给前端显示"门店上限 vs 当前实际"，房间页面顶部的三个数字就来自这里
    limits = {
        "max_rooms": settings.MAX_ROOM_COUNT,
        "max_capacity": settings.MAX_TOTAL_CAPACITY,
        "room_count": Room.objects.count(),
        "total_capacity": Room.objects.aggregate(total=Sum("capacity"))["total"] or 0,
        "selected": selected.isoformat(),
    }
    return ok({"items": items, "page": meta, "limits": limits})


def room_save(request, pk=None):
    """房间新增/修改：两道总量上限校验（房间数 + 全店床位）。"""
    instance = None
    if pk is not None:
        instance = Room.objects.filter(pk=pk).first()
        if instance is None:
            return fail({"__all__": ["该记录不存在或已被删除"]})
    elif Room.objects.count() >= settings.MAX_ROOM_COUNT:
        # 第一道：房间数量上限（新增时才判，改已有房间不受限）
        return fail(
            {"__all__": [f"门店房间数已达上限 {settings.MAX_ROOM_COUNT} 间，如需新增请先删除不再使用的房间"]}
        )

    form = RoomForm(request.POST, instance=instance)
    if form.is_valid():
        capacity = form.cleaned_data["capacity"]
        # 第二道：全店总床位上限。算"其他房间"的床位和时要把自己排除，否则编辑时会被自己占的名额卡住
        others = Room.objects.exclude(pk=instance.pk) if instance else Room.objects.all()
        used = others.aggregate(total=Sum("capacity"))["total"] or 0
        if used + capacity > settings.MAX_TOTAL_CAPACITY:
            remain = max(settings.MAX_TOTAL_CAPACITY - used, 0)
            return fail(
                {
                    "capacity": [
                        f"全店总床位上限为 {settings.MAX_TOTAL_CAPACITY} 个，其他房间已占 {used} 个，"
                        f"本间最多还能设 {remain} 个"
                    ]
                }
            )
        obj = form.save()
        return ok({"id": obj.id, "code": obj.code})
    return fail(form_errors(form))


def room_delete(request, pk):
    """删除房间：被预约引用时不允许删。"""
    obj = Room.objects.filter(pk=pk).first()
    if obj is None:
        return fail({"__all__": ["该记录不存在或已被删除"]})
    try:
        obj.delete()
    except ProtectedError:
        return fail({"__all__": ["该房间已被预约引用，无法删除"]})
    return ok({"id": pk})


# ---------- 服务项目 ----------
def service_list(request):
    """服务项目列表：名称模糊搜 + 分页。"""
    keyword = request.GET.get("q", "").strip()
    queryset = ServiceType.objects.all()
    if keyword:
        queryset = queryset.filter(name__icontains=keyword)
    objects, meta = paginate(queryset.order_by("id"), request.GET.get("page", 1))
    items = [
        {
            "id": obj.id,
            "name": obj.name,
            "price": str(obj.price),  # Decimal 转字符串，避免 JSON 精度丢失
            "unit": obj.unit,
            "unit_display": obj.get_unit_display(),  # day=按天、time=按次
            "duration_hours": obj.duration_hours,
        }
        for obj in objects
    ]
    return ok({"items": items, "page": meta})


def service_save(request, pk=None):
    """服务项目新增/修改。"""
    instance = None
    if pk is not None:
        instance = ServiceType.objects.filter(pk=pk).first()
        if instance is None:
            return fail({"__all__": ["该记录不存在或已被删除"]})

    form = ServiceTypeForm(request.POST, instance=instance)
    if form.is_valid():
        obj = form.save()
        return ok({"id": obj.id, "name": obj.name})
    return fail(form_errors(form))


def service_delete(request, pk):
    """删除服务项目：被预约引用时不允许删。"""
    obj = ServiceType.objects.filter(pk=pk).first()
    if obj is None:
        return fail({"__all__": ["该记录不存在或已被删除"]})
    try:
        obj.delete()
    except ProtectedError:
        return fail({"__all__": ["该服务项目已被预约引用，无法删除"]})
    return ok({"id": pk})
