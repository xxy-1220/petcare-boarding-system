"""门店预约容量：防止预约扎堆堆积。

床位是按「日期区间」占用的（portal.services.availability_for 已按日期算过），
这里再兜一层"未完成单总量"上限，防止一堆远期预约把额度占满、
到现场才发现人手/房间安排不过来。
"""

from django.conf import settings

from .models import Booking


def booking_capacity():
    """当前未完成预约的占用情况。

    used 用的是 active_queryset()：排除已完成/已取消/未到店，且离店日已过的僵尸单不算，
    否则历史遗留单会永久吃掉额度。
    返回 {'used': 已用, 'limit': 上限, 'remaining': 剩余, 'full': 是否已满}。
    """
    used = Booking.active_queryset().count()
    limit = max(int(getattr(settings, "MAX_ACTIVE_BOOKINGS", 24)), 1)  # 强制至少为 1，防配成 0 卡死
    return {
        "used": used,
        "limit": limit,
        "remaining": max(limit - used, 0),
        "full": used >= limit,
    }


def booking_capacity_error(message_prefix="本店未完成预约已达上限"):
    """满员时返回可直接交给 fail() 的错误 dict；没满返回 None。

    这样视图里只需两行：
        error = booking_capacity_error()
        if error: return fail(error)
    客户预约页与店员开单接口共用同一个判断，口径不会走偏。
    """
    capacity = booking_capacity()
    if not capacity["full"]:
        return None
    return {
        "__all__": [
            "{} {} 单（待入住 + 在住），请先处理已有预约或等客人离店后再接单".format(
                message_prefix, capacity["limit"]
            )
        ]
    }
