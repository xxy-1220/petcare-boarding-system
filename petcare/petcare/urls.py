"""根路由：把 5 个 app 的 URL 拼成一张总表。

页面路由都在 core.urls 里（含 archive/booking/stats 的页面入口），
接口统一以 /api/ 开头；客户中心单独挂在 /portal/。
"""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),        # Django 自带后台（staff 账号可进）
    path("", include("core.urls")),          # 店员侧所有页面：/、/pets/、/bookings/、/stats/ ...
    path("portal/", include("portal.urls")), # 客户中心：/portal/login/、/portal/、/portal/booking/ ...
    # 两个 app 共用 /api/ 前缀：Django 按顺序匹配，路径不冲突即可
    path("api/", include("archive.urls")),   # /api/owners/、/api/pets/、/api/rooms/、/api/services/
    path("api/", include("booking.urls")),   # /api/bookings/
    path("api/stats/", include("stats.urls")),  # /api/stats/monthly|species|services|status/
]

# 开发环境让 /media/ 直接可访问（生产应由 Nginx 之类托管静态与媒体文件）
urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
