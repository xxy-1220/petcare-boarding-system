"""统计层 app 配置。"""

from django.apps import AppConfig


class StatsConfig(AppConfig):
    """经营统计：4 个只读聚合接口 + ECharts 图表页。"""

    name = "stats"
