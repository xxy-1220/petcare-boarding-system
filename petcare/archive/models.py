"""基础档案模型：主人、宠物、房间、服务项目。

这一层只描述"有哪些人和资源"，不含预约业务逻辑；
被 booking 用外键引用时统一用 PROTECT，防止删档案毁掉历史业务。
"""

from django.conf import settings
from django.core.validators import RegexValidator
from django.db import models
from django.utils import timezone

# 手机号规则：1 开头、第二位 3-9、共 11 位。档案层与客户注册共用这一个校验器
phone_validator = RegexValidator(r"^1[3-9]\d{9}$", "请输入有效的 11 位手机号")


class Owner(models.Model):
    """宠物主人（客户档案）。

    手机号是档案的天然标识（unique），也是客户注册时"认领老档案"的凭据。
    """

    name = models.CharField("主人姓名", max_length=20)
    phone = models.CharField("手机号", max_length=11, unique=True, validators=[phone_validator])
    address = models.CharField("住址", max_length=100, blank=True, default="")  # 上门接送要用，选填
    # 与登录账号一对一；SET_NULL 表示账号注销后档案仍保留，历史预约不断链
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="owner_profile",  # 反向取法：user.owner_profile，中间件与权限判断都靠它
        verbose_name="客户账号",
    )
    created_at = models.DateTimeField("创建时间", auto_now_add=True)

    class Meta:
        verbose_name = "宠物主人"
        verbose_name_plural = "宠物主人"
        ordering = ["-id"]

    def __str__(self):
        return f"{self.name}({self.phone})"


class Pet(models.Model):
    """宠物档案。"""

    # 只承接猫和狗（业务范围刻意收窄，规则才能做细）
    SPECIES_CHOICES = [
        ("cat", "猫"),
        ("dog", "狗"),
    ]

    # 主人删了宠物跟着删（CASCADE）：宠物本身依附于主人关系
    owner = models.ForeignKey(Owner, on_delete=models.CASCADE, related_name="pets", verbose_name="主人")
    name = models.CharField("宠物名", max_length=20)
    species = models.CharField("物种", max_length=10, choices=SPECIES_CHOICES, default="cat")
    breed = models.CharField("品种", max_length=30, blank=True, default="")
    birthday = models.DateField("出生日期", null=True, blank=True)
    weight = models.DecimalField("体重(kg)", max_digits=5, decimal_places=2, null=True, blank=True)
    # 上传路径：文件存 media/pets/，数据库里只存相对路径（如 pets/xxx.jpg）
    photo = models.ImageField("照片", upload_to="pets/", blank=True, null=True)
    note = models.CharField("备注", max_length=200, blank=True, default="")
    created_at = models.DateTimeField("建档时间", auto_now_add=True)

    class Meta:
        verbose_name = "宠物"
        verbose_name_plural = "宠物"
        ordering = ["-id"]
        constraints = [
            # 同一主人名下不能有两只同名宠物（否则客户选宠物时无法区分）
            models.UniqueConstraint(fields=["owner", "name"], name="uniq_owner_pet_name"),
        ]

    def __str__(self):
        return f"{self.name}({self.get_species_display()})"


class Room(models.Model):
    """房间/笼位资源。capacity 表示"这一间最多能同时住几只"。"""

    ROOM_TYPE_CHOICES = [
        ("cat", "猫舍"),
        ("small_dog", "小型犬房"),
        ("big_dog", "大型犬房"),
        ("isolation", "隔离房"),  # 新入住观察用，不对外算余位
    ]

    code = models.CharField("房间编号", max_length=10, unique=True)
    room_type = models.CharField("房间类型", max_length=12, choices=ROOM_TYPE_CHOICES, default="cat")
    capacity = models.PositiveSmallIntegerField("可容纳数量", default=1)
    note = models.CharField("备注", max_length=100, blank=True, default="")

    class Meta:
        verbose_name = "房间"
        verbose_name_plural = "房间"
        ordering = ["code"]

    def __str__(self):
        return f"{self.code}({self.get_room_type_display()})"

    # 与 booking.models.Booking.CLOSED_STATUS 保持一致。
    # 为什么不直接 import：archive 是 booking 的依赖（Booking 的外键指向这里），
    # 反向 import 会循环依赖，所以只能约定两份值手工同步。
    CLOSED_STATUS_VALUES = ("done", "cancelled", "no_show")

    def occupancy_on(self, day=None):
        """指定日期这天，本房间占用了几个位置。

        判断口径：入住日 <= 这天 < 离店日（离店当天不算住）。
        这是全项目最关键的一个查询 —— 不能简单数"未结束的单"，
        否则 8 月、11 月、12 月互不重叠的 4 单会叠成"容量 2 占用 4"的假满。
        """
        day = day or timezone.localdate()
        return (
            self.bookings.exclude(status__in=self.CLOSED_STATUS_VALUES)
            .filter(check_in__lte=day, check_out__gt=day)
            .count()
        )

    @property
    def occupancy(self):
        """今天的占用数（模板里直接用的快捷属性）。"""
        return self.occupancy_on()

    @property
    def active_total(self):
        """本房间尚未结束的预约总单数（跨日期累加）。

        仅作参考展示，不能当占用看 —— 它会把不同月份的单加在一起。
        """
        return self.bookings.exclude(status__in=self.CLOSED_STATUS_VALUES).count()

    @property
    def is_occupied(self):
        """今天是否已满。"""
        return self.occupancy >= self.capacity


class ServiceType(models.Model):
    """服务项目（寄养、洗护、接送等）。"""

    UNIT_CHOICES = [
        ("day", "每天"),   # 按天计价：金额 = 单价 × 天数（寄养）
        ("once", "每次"),  # 按次计价：金额 = 单价（洗护、接送）
    ]

    name = models.CharField("服务名称", max_length=20, unique=True)
    price = models.DecimalField("单价(元)", max_digits=8, decimal_places=2, default=0)
    unit = models.CharField("计价单位", max_length=8, choices=UNIT_CHOICES, default="day")
    duration_hours = models.PositiveSmallIntegerField("服务时长(小时)", default=24)

    class Meta:
        verbose_name = "服务项目"
        verbose_name_plural = "服务项目"
        ordering = ["id"]

    def __str__(self):
        return f"{self.name}({self.price}元/{self.get_unit_display()})"
