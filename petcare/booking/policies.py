"""取消政策：免费取消窗口、退款与扣款。

规则：
- 入住日 0 点往前推 FREE_CANCEL_HOURS 小时（默认 24，即入住前一天 0 点）之前取消 → 全额退；
- 超过这个时间点取消（含在住期间取消）→ 不退金额，全额计入扣款；
- 客人到日期没来（待入住挂着）→ 标记「未到店」，同样不退款。
"""

from decimal import Decimal

from django.utils import timezone

FREE = "free"
LATE = "late"
NO_SHOW = "no_show"


def cancel_preview(booking, now=None):
    """返回此刻取消的结果：是否免费、截止时间、退款与扣款金额。"""
    now = now or timezone.now()
    deadline = booking.cancel_deadline()
    free = now < deadline
    amount = booking.amount
    return {
        "free": free,
        "deadline": deadline,
        "refund": amount if free else Decimal("0.00"),
        "fee": Decimal("0.00") if free else amount,
        "label": "免费取消，全额退款" if free else "已过免费取消期，不退还金额",
    }


def apply_cancel(booking, now=None):
    """按政策取消预约并写入退款结果，返回 cancel_preview 的结果。"""
    preview = cancel_preview(booking, now)
    stamp = now or timezone.now()
    booking.status = "cancelled"
    booking.cancel_type = FREE if preview["free"] else LATE
    booking.refund_amount = preview["refund"]
    booking.cancel_fee = preview["fee"]
    booking.cancelled_at = stamp
    booking.save(
        update_fields=["status", "cancel_type", "refund_amount", "cancel_fee", "cancelled_at"]
    )
    return preview


def apply_no_show(booking, now=None):
    """到日期没来：标记未到店，不退款。"""
    stamp = now or timezone.now()
    booking.status = "no_show"
    booking.cancel_type = NO_SHOW
    booking.refund_amount = Decimal("0.00")
    booking.cancel_fee = booking.amount
    booking.cancelled_at = stamp
    booking.save(
        update_fields=["status", "cancel_type", "refund_amount", "cancel_fee", "cancelled_at"]
    )
    return booking
