from django.db import models


class StaffNotice(models.Model):
    """店员站内提醒：客户自助预约、客户取消等需要前台处理的事件。

    为什么不用 Django messages：messages 跟着 session 走、看完就没了，
    而站内信要长期留在库里当"待办"，还要统计未读条数给侧栏做角标。
    """

    KIND_CHOICES = [
        ("booking", "客户新预约"),
        ("cancel", "客户取消"),
        ("info", "系统消息"),
    ]

    kind = models.CharField("类型", max_length=10, choices=KIND_CHOICES, default="info")
    title = models.CharField("标题", max_length=120)
    content = models.TextField("详情", blank=True, default="")
    link = models.CharField("跳转链接", max_length=200, blank=True, default="")  # 点开提醒后跳到哪一页
    is_read = models.BooleanField("已读", default=False)
    created_at = models.DateTimeField("创建时间", auto_now_add=True)

    class Meta:
        verbose_name = "店员提醒"
        verbose_name_plural = "店员提醒"
        ordering = ["-created_at"]  # 默认最新的排在最前面

    def __str__(self):
        return self.title
