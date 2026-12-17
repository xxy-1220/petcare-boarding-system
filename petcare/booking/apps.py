"""业务层 app 配置。"""

from django.apps import AppConfig


class BookingConfig(AppConfig):
    """预约业务：预约单模型、容量计算、取消政策。"""

    name = "booking"
