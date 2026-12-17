"""客户中心 app 配置。

verbose_name 会显示在 Django Admin 侧边栏，所以这里配了中文名。
"""

from django.apps import AppConfig


class PortalConfig(AppConfig):
    """客户侧：注册登录、我的宠物、我的资料、自助预约与取消。"""

    default_auto_field = "django.db.models.BigAutoField"
    name = "portal"
    verbose_name = "客户中心"
