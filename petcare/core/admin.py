"""站内提醒后台注册（历史提醒可在 /admin/ 里回溯）。"""

from django.contrib import admin

from .models import StaffNotice


@admin.register(StaffNotice)
class StaffNoticeAdmin(admin.ModelAdmin):
    """提醒记录：按类型与已读状态筛选，最新在前。"""

    list_display = ["title", "kind", "is_read", "created_at"]
    list_filter = ["kind", "is_read"]
    search_fields = ["title", "content"]
    ordering = ["-created_at"]  # 减号表示倒序，最新的排最上
