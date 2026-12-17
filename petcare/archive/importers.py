"""Excel 批量导入宠物档案（openpyxl 解析）。

设计原则：能导入多少算多少 —— 单行错误不影响其他行，
最后返回"新增几条、跳过几条、失败哪些行及原因"，店员据此修表重传。
"""

import re

from openpyxl import load_workbook

from .models import Owner, Pet

PHONE_RE = re.compile(r"^1[3-9]\d{9}$")
# 物种中文/英文都接受，统一映射到模型里的 cat/dog。'犬'算狗。
SPECIES_MAP = {"猫": "cat", "狗": "dog", "犬": "dog", "cat": "cat", "dog": "dog"}
# 表头固定，用于校验用户有没有选错文件
EXPECTED_HEADERS = ["主人姓名", "手机号", "宠物名", "物种", "品种", "体重", "备注"]


def _cell(row, index):
    """安全取单元格：越界返回空串，None 转空串，其余 strip 成字符串。"""
    if index >= len(row):
        return ""
    value = row[index]
    return "" if value is None else str(value).strip()


def import_pets(file_obj):
    """解析 Excel 并批量建宠物档案。

    返回两种结果：
    - 致命错误：{"fatal": "原因"}（文件读不了、表头不对、空表）—— 一条都没导
    - 正常结果：{"created", "skipped", "failed": [{"row","message"}], "total"}

    去重逻辑：按手机号 get_or_create 主人；同一主人下同名宠物已存在则跳过（skipped）。
    """
    try:
        # data_only=True：读单元格的计算结果而不是公式本身
        workbook = load_workbook(file_obj, data_only=True)
    except Exception as exc:  # noqa: BLE001
        return {"fatal": f"无法读取 Excel 文件：{exc}"}

    sheet = workbook.active
    rows = [list(row) for row in sheet.iter_rows(values_only=True)]
    if not rows:
        return {"fatal": "表格是空的，没有可导入的数据"}

    # 只校验前两列表头（主人姓名、手机号）：允许用户在后面加自己的列
    header = [_cell(rows[0], i) for i in range(len(rows[0]))]
    if header[:2] != EXPECTED_HEADERS[:2]:
        return {
            "fatal": "表头不符合要求，第一行应依次为："
            + "、".join(EXPECTED_HEADERS)
        }

    created, skipped, failed = 0, 0, []
    # start=2：Excel 第 1 行是表头，数据从第 2 行开始，报错时行号与用户看到的行号一致
    for row_no, row in enumerate(rows[1:], start=2):
        owner_name = _cell(row, 0)
        phone = _cell(row, 1)
        pet_name = _cell(row, 2)
        species_text = _cell(row, 3)
        breed = _cell(row, 4)
        weight_text = _cell(row, 5)
        note = _cell(row, 6)

        # 整行都空（常见于表格末尾的空行）直接跳过，不算失败
        if not any([owner_name, phone, pet_name]):
            continue

        if not owner_name or not phone or not pet_name:
            failed.append({"row": row_no, "message": "主人姓名、手机号、宠物名为必填"})
            continue
        if not PHONE_RE.match(phone):
            failed.append({"row": row_no, "message": f"手机号格式不正确：{phone}"})
            continue

        if species_text and species_text not in SPECIES_MAP:
            failed.append({"row": row_no, "message": f"物种只支持猫或狗，当前填的是：{species_text}"})
            continue
        species = SPECIES_MAP.get(species_text, "cat")  # 物种空着默认猫，与模型默认值一致

        weight = None
        if weight_text:
            try:
                weight = float(weight_text)
            except ValueError:
                failed.append({"row": row_no, "message": f"体重不是数字：{weight_text}"})
                continue

        # 主人按手机号复用：同一家有多只宠物时只建一份档案
        owner, owner_created = Owner.objects.get_or_create(
            phone=phone, defaults={"name": owner_name}
        )
        # 重复判断：同主人同名宠物视为重复，跳过而不是报错（重传同一个文件不会重复建）
        if Pet.objects.filter(owner=owner, name=pet_name).exists():
            skipped += 1
            continue

        # 品种/备注按模型长度截断，避免超长导致整行失败
        Pet.objects.create(
            owner=owner,
            name=pet_name,
            species=species,
            breed=breed[:30],
            weight=weight,
            note=note[:200],
        )
        created += 1

    return {"created": created, "skipped": skipped, "failed": failed, "total": created + skipped + len(failed)}
