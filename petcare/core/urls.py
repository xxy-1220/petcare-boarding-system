"""店员侧 URL 总表（挂在根路径 "/" 下）。

两个层次：
- 页面路由：/, /login/, /owners/, /pets/, /rooms/, /services/, /bookings/, /stats/, /notices/, /query/
- 少量页面级接口：/captcha/（验证码图片）、/api/public/query/（免登录查询）
其余业务 CRUD 接口在 archive/booking/stats 三个 app 的 urls.py 里，都挂在 /api/ 下。

注意 `name=` 的用法：模板里写 {% url 'index' %}，视图里写 redirect("portal_home")，
都靠这个名字，改名时只需改这里。
"""

from django.urls import path

from archive import views as archive_views
from booking import views as booking_views
from stats import views as stats_views

from . import views

urlpatterns = [
    path("", views.index_view, name="index"),           # 店员首页（含待办提醒）
    path("login/", views.login_view, name="login"),     # 店员登录（带验证码）
    path("logout/", views.logout_view, name="logout"),
    path("captcha/", views.captcha_view, name="captcha"),  # 返回 PNG 图片，不走 JSON
    path("query/", views.owner_query, name="owner_query"), # 免登录客户自助查询页
    path("api/public/query/", views.public_query, name="public_query"),  # 上面那页的取数接口

    path("notices/", views.notices_page, name="notices_page"),           # 消息提醒列表
    path("notices/read-all/", views.notice_read_all, name="notice_read_all"),  # 全部已读
    path("notices/<int:pk>/read/", views.notice_read, name="notice_read"),     # 单条已读

    # 四个档案模块 + 预约 + 统计的"页面壳"，数据由前端再调 /api/ 接口
    path("owners/", archive_views.owners_page, name="owners_page"),
    path("pets/", archive_views.pets_page, name="pets_page"),
    path("rooms/", archive_views.rooms_page, name="rooms_page"),
    path("services/", archive_views.services_page, name="services_page"),
    path("bookings/", booking_views.bookings_page, name="bookings_page"),
    path("stats/", stats_views.stats_page, name="stats_page"),
]
