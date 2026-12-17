"""预约接口路由（挂在 /api/ 下）。"""

from django.urls import path

from . import views

urlpatterns = [
    path("bookings/", views.booking_list, name="booking_list"),          # 列表（支持状态/来源/分页）
    path("bookings/options/", views.booking_options, name="booking_options"),  # 宠物/服务/房间下拉
    path("bookings/save/", views.booking_save, name="booking_save"),     # 新增
    path("bookings/<int:pk>/save/", views.booking_save, name="booking_update"),  # 修改
    path("bookings/<int:pk>/status/", views.booking_status, name="booking_status"),  # 改状态（入住/完成/取消/未到店）
    path("bookings/<int:pk>/delete/", views.booking_delete, name="booking_delete"),
]
