"""统计接口路由（挂在 /api/stats/ 下），四个都是只读 GET。"""

from django.urls import path

from . import views

urlpatterns = [
    path("monthly/", views.monthly_bookings, name="stats_monthly"),   # 近 6 个月预约数（折线）
    path("species/", views.pet_species, name="stats_species"),        # 物种分布（饼图）
    path("services/", views.service_usage, name="stats_services"),    # 服务使用排行（柱状）
    path("status/", views.booking_status, name="stats_status"),       # 状态占比（环形）
]
