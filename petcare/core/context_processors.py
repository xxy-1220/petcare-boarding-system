"""模板全局变量：给店员侧页面提供待办计数与预约容量。

在 settings.TEMPLATES 的 context_processors 里注册（settings.py:70），
所以每个店员模板都能直接用 unread_notice_count 这些变量，不必各自查库。
"""


def staff_alerts(request):
    """返回三个变量：客户待确认单数、未读提醒数、预约容量。

    只对已登录的店员（is_staff）生效；客户与未登录用户返回空字典，
    避免客户页面也白白多查三次库。
    """
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated or not user.is_staff:
        return {}

    # 放在函数内部 import：避免 app 加载阶段就触发模型导入，减少循环依赖风险
    from booking.capacity import booking_capacity
    from core.models import StaffNotice
    from booking.models import Booking

    # 客户自助提交、还没被店员处理的单子（经办人是绑定了主人档案的客户账号）
    pending_customer = Booking.objects.filter(
        status="pending",
        created_by__isnull=False,
        created_by__owner_profile__isnull=False,
    ).count()

    return {
        "pending_customer_count": pending_customer,                        # 侧栏"寄养预约"角标
        "unread_notice_count": StaffNotice.objects.filter(is_read=False).count(),  # 侧栏"消息提醒"角标
        "booking_capacity": booking_capacity(),                            # 预约页显示的已用/上限
    }
