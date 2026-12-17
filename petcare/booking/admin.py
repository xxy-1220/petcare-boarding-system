"""预约单后台注册。

核心业务表，后台重点配了：状态筛选、日期层级导航、跨表搜索、外键自动补全。
"""

from django.contrib import admin

from .models import Booking


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    """一条记录就是一张预约单（含金额、天数、状态、经办人）。"""

    # 列表列：宠物 / 房间 / 服务 / 起止日期 / 天数 / 金额 / 状态 / 经办人
    list_display = ("pet", "room", "service", "check_in", "check_out", "days", "amount", "status", "created_by")
    list_filter = ("status", "created_at")
    # 可以按"宠物名、主人名、主人手机号、房间编号"搜到这张单
    search_fields = ("pet__name", "pet__owner__name", "pet__owner__phone", "room__code")
    date_hierarchy = "check_in"  # 顶部出现"年 > 月 > 日"的日期导航条
    # 三个外键都用输入即搜，避免几百条数据的长下拉
    autocomplete_fields = ("pet", "room", "service")
