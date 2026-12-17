"""档案层 app 配置。

Django 3.2 起用 AppConfig 声明应用，`name` 必须是包的导入路径。
"""

from django.apps import AppConfig


class ArchiveConfig(AppConfig):
    """档案管理中台：主人 / 宠物 / 房间 / 服务项目。"""

    name = "archive"
