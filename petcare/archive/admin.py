"""档案层后台注册（Django Admin）。

Admin 只作为"运维兜底入口"（超级管理员 staff 可进 /admin/），
日常业务都在自建页面完成。这里配置展示列、筛选、搜索，让后台也能用。
"""

from django.contrib import admin

from .models import Owner, Pet, Room, ServiceType


@admin.register(Owner)
class OwnerAdmin(admin.ModelAdmin):
    """主人档案：列表显示姓名/电话/住址/建档时间。"""

    list_display = ("name", "phone", "address", "created_at")
    search_fields = ("name", "phone")   # 后台顶部搜索框
    list_filter = ("created_at",)       # 右侧按建档日期筛选


@admin.register(Pet)
class PetAdmin(admin.ModelAdmin):
    """宠物档案：可按物种筛选，主人字段支持自动补全搜索。"""

    list_display = ("name", "owner", "species", "breed", "weight", "created_at")
    list_filter = ("species",)
    # 跨表搜索要写成 owner__name 这种双下划线路径，指向关联表字段
    search_fields = ("name", "breed", "owner__name", "owner__phone")
    autocomplete_fields = ("owner",)  # 主人太多时用输入即搜的控件，而不是长长的下拉框


@admin.register(Room)
class RoomAdmin(admin.ModelAdmin):
    """房间档案：按房型筛选，看编号与床位数。"""

    list_display = ("code", "room_type", "capacity", "note")
    list_filter = ("room_type",)
    search_fields = ("code", "note")


@admin.register(ServiceType)
class ServiceTypeAdmin(admin.ModelAdmin):
    """服务项目：按计价单位（按天/按次）筛选。"""

    list_display = ("name", "price", "unit", "duration_hours")
    list_filter = ("unit",)
    search_fields = ("name",)
