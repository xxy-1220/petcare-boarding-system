"""客户中心路由（根路由挂在 /portal/ 前缀下）。

和店员侧的最大区别：这里是"整页跳转"为主，不是 Ajax。
只有余位查询一个接口（availability_api）返回 JSON。
"""

from django.urls import path

from . import views

urlpatterns = [
    path("login/", views.portal_login, name="portal_login"),
    path("register/", views.portal_register, name="portal_register"),
    path("logout/", views.portal_logout, name="portal_logout"),
    path("", views.portal_home, name="portal_home"),           # /portal/ 本身就是首页
    path("pets/", views.portal_pets, name="portal_pets"),
    path("profile/", views.portal_profile, name="portal_profile"),
    path("booking/", views.portal_booking, name="portal_booking"),      # 新建预约
    path("bookings/", views.portal_bookings, name="portal_bookings"),  # 我的预约
    path("bookings/<int:pk>/cancel/", views.booking_cancel, name="portal_booking_cancel"),
    path("api/availability/", views.availability_api, name="portal_availability"),  # 余位 JSON
]
