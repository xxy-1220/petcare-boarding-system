"""寄养预约模型：整个项目的业务核心。

一条 Booking = 一只宠物在一个日期区间内占用一个房间（可选）+ 一项服务，
天数与金额在保存时自动算好写进库，不允许人工填写。
"""

from datetime import datetime, time, timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

from archive.models import Pet, Room, ServiceType


class Booking(models.Model):
    """寄养/服务预约业务记录。"""

    # 状态机：待入住 → 在住 → 已完成；待入住/在住都可以取消；到期没来记未到店
    STATUS_CHOICES = [
        ("pending", "待入住"),
        ("staying", "在住"),
        ("done", "已完成"),
        ("cancelled", "已取消"),
        ("no_show", "未到店"),
    ]
    # 已关闭的状态：这些单不再占床位、不再算进预约额度。
    # 全站唯一的"不占床"口径，房间占用、房位余量、容量上限都引用它，
    # 所以当初把 no_show 加进来时，一改就全站生效。
    CLOSED_STATUS = ("done", "cancelled", "no_show")

    # 取消/未到店的结算分类：免费取消、超时取消、未到店
    CANCEL_TYPE_CHOICES = [
        ("free", "免费取消"),
        ("late", "超时取消"),
        ("no_show", "未到店"),
    ]

    # —— 业务字段 ——
    # 三个外键都用 PROTECT：档案被预约引用后不能随手删，避免历史账断链
    pet = models.ForeignKey(Pet, on_delete=models.PROTECT, related_name="bookings", verbose_name="宠物")
    room = models.ForeignKey(
        Room, on_delete=models.PROTECT, related_name="bookings", verbose_name="房间",
        null=True, blank=True,  # 洗护、接送这类按次服务不需要房间
    )
    service = models.ForeignKey(
        ServiceType, on_delete=models.PROTECT, related_name="bookings", verbose_name="服务项目"
    )
    check_in = models.DateField("入住日期")
    check_out = models.DateField("离店日期")

    # —— 自动计算字段（editable=False，表单里改不了）——
    days = models.PositiveIntegerField("天数", default=1, editable=False)
    amount = models.DecimalField("金额(元)", max_digits=10, decimal_places=2, default=0, editable=False)

    status = models.CharField("状态", max_length=10, choices=STATUS_CHOICES, default="pending")
    # 经办人：店员开单记店员账号，客户自助预约记客户账号（SET_NULL 允许账号注销后留单）
    created_by = models.ForeignKey(
        "auth.User", on_delete=models.SET_NULL, null=True, blank=True,
        related_name="bookings", verbose_name="经办人",
    )
    created_at = models.DateTimeField("创建时间", auto_now_add=True)

    # —— 取消 / 未到店的结算结果 ——
    refund_amount = models.DecimalField(
        "退款金额(元)", max_digits=10, decimal_places=2, default=0, editable=False
    )
    cancel_fee = models.DecimalField(
        "扣除金额(元)", max_digits=10, decimal_places=2, default=0, editable=False
    )
    cancel_type = models.CharField(
        "取消类型", max_length=10, choices=CANCEL_TYPE_CHOICES, blank=True, default=""
    )
    cancelled_at = models.DateTimeField("取消时间", null=True, blank=True)

    class Meta:
        verbose_name = "寄养预约"
        verbose_name_plural = "寄养预约"
        ordering = ["-id"]  # 默认新单在前

    def __str__(self):
        return f"{self.pet} {self.check_in}~{self.check_out}"

    @classmethod
    def active_queryset(cls):
        """仍未结束、且还会占用未来床位的预约（待入住 + 在住 + 离店日没过的）。

        为什么要卡 check_out > 今天：8 月挂着没处理的"僵尸单"如果也算数，
        预约额度（MAX_ACTIVE_BOOKINGS）会被历史数据永久吃掉。
        """
        today = timezone.localdate()
        return cls.objects.exclude(status__in=cls.CLOSED_STATUS).filter(check_out__gt=today)

    def cancel_deadline(self):
        """免费取消的截止时间 = 入住日 0 点往前推 FREE_CANCEL_HOURS 小时。

        默认 24 小时，也就是"入住前一天 0 点"。
        这里必须 make_aware：数据库存的是带时区的 datetime，直接和 timezone.now() 比会 TypeError。
        """
        hours = max(int(getattr(settings, "FREE_CANCEL_HOURS", 24)), 0)  # 配置为 0 表示入住日 0 点前都可退
        anchor = timezone.make_aware(datetime.combine(self.check_in, time.min))
        return anchor - timedelta(hours=hours)

    def can_cancel_free(self, now=None):
        """此刻取消是否还在免费窗口内（模板里直接调用，不需要参数）。"""
        now = now or timezone.now()
        return now < self.cancel_deadline()

    def clean(self):
        """业务校验：日期合理性 + 宠物时段不重叠 + 房间不超容量。

        注意：Django 的 save() 不会自动调用 clean()，
        所以客户预约那条链路必须显式 booking.full_clean()（portal/views.py:268），
        否则时段冲突能直接存进库。
        """
        errors = {}
        # 1) 离店必须晚于入住（同一天入住当天走，按 1 天计费是不允许的）
        if self.check_in and self.check_out and self.check_out <= self.check_in:
            errors["check_out"] = "离店日期必须晚于入住日期"

        if not errors and self.pet_id and self.check_in and self.check_out:
            # 2) 同一只宠物时段不能重叠：区间相交的通用判断是 start < 别人end 且 end > 别人start
            overlap = (
                Booking.objects.exclude(pk=self.pk)                   # 编辑时要排除自己
                .exclude(status__in=self.CLOSED_STATUS)               # 已关闭的单不算占位
                .filter(pet_id=self.pet_id, check_in__lt=self.check_out, check_out__gt=self.check_in)
            )
            if overlap.exists():
                errors["pet"] = "这只宠物在该时间段已有未结束的预约"

            # 3) 房间容量：该时段已有 N 单，再加这一单不能超过房间 capacity
            if self.room_id:
                room_overlap = (
                    Booking.objects.exclude(pk=self.pk)
                    .exclude(status__in=self.CLOSED_STATUS)
                    .filter(room_id=self.room_id, check_in__lt=self.check_out, check_out__gt=self.check_in)
                    .count()
                )
                capacity = self.room.capacity if self.room_id else 1
                if room_overlap >= capacity:
                    errors["room"] = "该房间在此时间段已满"

        if errors:
            # 用字段名做 key 抛出，表单层能精确挂到对应输入框下
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        """保存前自动算天数与金额，然后真正写库。

        - 天数：按离店-入住的天数，最少 1 天
        - 金额：按天服务 = 单价 × 天数；按次服务 = 单价（洗护、接送）
        这样前端只需要填日期和服务，钱不会算错、也不会被手改。
        """
        if self.check_in and self.check_out:
            self.days = max(1, (self.check_out - self.check_in).days)
        else:
            self.days = 1

        if self.service_id:
            if self.service.unit == "day":
                self.amount = self.service.price * self.days
            else:
                self.amount = self.service.price
        super().save(*args, **kwargs)
