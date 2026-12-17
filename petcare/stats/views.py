"""统计接口：4 个只读聚合，数据全部来自数据库真实聚合（不是前端假数据）。

前端 ECharts 只负责画，取数一律走这里返回的 JSON。
"""

from django.db.models import Count
from django.db.models.functions import TruncMonth
from django.shortcuts import render
from django.utils import timezone

from archive.models import Pet
from booking.models import Booking
from core.responses import ok


def stats_page(request):
    """统计页壳，图表由前端调下面 4 个接口后绘制。"""
    return render(request, "stats.html")


def _last_months(count=6):
    """生成最近 N 个月的 'YYYY-MM' 标签（含本月），按时间正序。

    为什么要自己算：TruncMonth 只会返回"有数据的月份"，
    中间没单的月份不会出现，折线图会断档，所以先造好完整标签再用 0 补齐。
    """
    today = timezone.localdate()
    year, month = today.year, today.month
    labels = []
    for _ in range(count):
        labels.append(f"{year}-{month:02d}")
        month -= 1
        if month == 0:  # 跨年回退
            month = 12
            year -= 1
    return list(reversed(labels))


def monthly_bookings(request):
    """近 6 个月新开预约数（折线图）。

    聚合写法：先按 created_at 截断到月（TruncMonth），再按月 group by 计数。
    """
    labels = _last_months(6)
    start = labels[0] + "-01"  # 只查这 6 个月的原始数据，范围越小越快

    rows = (
        Booking.objects.filter(created_at__date__gte=start)
        .annotate(month=TruncMonth("created_at"))
        .values("month")
        .annotate(count=Count("id"))
    )
    # 转成 {"2026-06": 5} 的字典，再按标签顺序取值，缺的月份补 0
    counts = {row["month"].strftime("%Y-%m"): row["count"] for row in rows if row["month"]}
    data = [counts.get(label, 0) for label in labels]
    return ok({"labels": labels, "values": data})


def pet_species(request):
    """宠物物种分布（饼图）：按 species 分组计数，转成中文标签。"""
    rows = Pet.objects.values("species").annotate(count=Count("id")).order_by("-count")
    labels_map = dict(Pet.SPECIES_CHOICES)
    data = [{"name": labels_map.get(row["species"], row["species"]), "value": row["count"]} for row in rows]
    return ok({"data": data, "total": sum(item["value"] for item in data)})


def service_usage(request):
    """服务项目使用排行（柱状图）：按服务名分组统计预约单数。"""
    rows = (
        Booking.objects.values("service__name").annotate(count=Count("id")).order_by("-count")
    )
    # service 允许为空的历史单，空名统一显示"未指定"
    data = [{"name": row["service__name"] or "未指定", "value": row["count"]} for row in rows]
    return ok({"data": data})


def booking_status(request):
    """预约状态占比（环形图）：pending/staying/done/cancelled/no_show 各多少单。"""
    rows = Booking.objects.values("status").annotate(count=Count("id"))
    labels_map = dict(Booking.STATUS_CHOICES)
    data = [{"name": labels_map.get(row["status"], row["status"]), "value": row["count"]} for row in rows]
    return ok({"data": data})
