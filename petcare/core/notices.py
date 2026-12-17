"""店员站内提醒的生成入口。

客户在 portal 侧提交预约、取消预约时调用这里的函数，
写一条 StaffNotice，店员在「消息提醒」页能看到并标记已读。
只有 portal/views.py 调这两个函数，所以"提醒是谁产生的"很清晰。
"""

from .models import StaffNotice


def _detail(booking):
    """把一条预约格式化成多行文本，作为提醒的正文。

    形如：
        猫「团子」· 标准寄养
        2026-12-04 至 2026-12-08（4 天）
        金额 ¥320.00
        客户：王芳（13800000001）
    """
    pet = booking.pet
    owner = pet.owner
    return (
        f"{pet.get_species_display()}「{pet.name}」· {booking.service.name}\n"
        f"{booking.check_in:%Y-%m-%d} 至 {booking.check_out:%Y-%m-%d}（{booking.days} 天）\n"
        f"金额 ¥{booking.amount}\n"
        f"客户：{owner.name}（{owner.phone}）"
    )


def notify_customer_booking(booking):
    """客户提交自助预约 → 生成一条"待确认"提醒。

    link 指向 /bookings/?pending=1：店员点开提醒就直接落到"客户待确认"筛选，
    不用自己再找单子。
    """
    return StaffNotice.objects.create(
        kind="booking",
        title="客户自助预约：{} 为「{}」申请寄养".format(booking.pet.owner.name, booking.pet.name),
        content=_detail(booking),
        link="/bookings/?pending=1",
    )


def notify_customer_cancel(booking):
    """客户取消预约 → 生成一条取消提醒，让店员知道床位空出来了。"""
    return StaffNotice.objects.create(
        kind="cancel",
        title="客户取消预约：{} 的「{}」".format(booking.pet.owner.name, booking.pet.name),
        content=_detail(booking),
        link="/bookings/",
    )
