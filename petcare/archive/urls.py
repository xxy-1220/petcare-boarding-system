"""档案接口路由（在根路由里挂在 /api/ 前缀下）。

规律：列表 GET、保存 POST、删除 POST。
保存接口有两条路由指向同一个视图 —— 不带 pk 是新增，带 pk 是修改。
"""

from django.urls import path

from . import views

urlpatterns = [
    # 主人
    path("owners/", views.owner_list, name="owner_list"),
    path("owners/address-export/", views.owner_address_export, name="owner_address_export"),  # 导出 xlsx
    path("owners/options/", views.owner_options, name="owner_options"),                        # 下拉选项
    path("owners/save/", views.owner_save, name="owner_save"),                                # 新增
    path("owners/<int:pk>/save/", views.owner_save, name="owner_update"),                     # 修改
    path("owners/<int:pk>/delete/", views.owner_delete, name="owner_delete"),                 # 删除
    # 宠物
    path("pets/", views.pet_list, name="pet_list"),
    path("pets/save/", views.pet_save, name="pet_save"),
    path("pets/<int:pk>/save/", views.pet_save, name="pet_update"),
    path("pets/<int:pk>/delete/", views.pet_delete, name="pet_delete"),
    path("pets/import/", views.pet_import, name="pet_import"),      # Excel 上传导入
    path("pets/template-open/", views.pet_template_open, name="pet_template_open"),  # 用 Excel 打开项目目录里的模板
    # 房间
    path("rooms/", views.room_list, name="room_list"),
    path("rooms/save/", views.room_save, name="room_save"),
    path("rooms/<int:pk>/save/", views.room_save, name="room_update"),
    path("rooms/<int:pk>/delete/", views.room_delete, name="room_delete"),
    # 服务项目
    path("services/", views.service_list, name="service_list"),
    path("services/save/", views.service_save, name="service_save"),
    path("services/<int:pk>/save/", views.service_save, name="service_update"),
    path("services/<int:pk>/delete/", views.service_delete, name="service_delete"),
]
