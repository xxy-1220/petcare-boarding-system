"""公共层 app 配置。"""

from django.apps import AppConfig


class CoreConfig(AppConfig):
    """公共能力：统一响应、分页、验证码、中间件、站内提醒。"""

    name = "core"
