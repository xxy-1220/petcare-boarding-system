"""把「入住日期已经过去、状态还是待入住」的预约标记为未到店。

用法：
    python manage.py mark_no_show            # 真正标记
    python manage.py mark_no_show --dry-run  # 只列出来看，不改库

业务含义：客人到期没来，按取消政策不退款（退款额 0、扣款额 = 订单金额），
标记后这条单不再占用床位和预约额度。
"""

from django.core.management.base import BaseCommand
from django.utils import timezone

from booking.models import Booking
from booking.policies import apply_no_show


class Command(BaseCommand):
    """批量处理"过期未到店"的单据。"""

    help = "把入住日已过、仍处于待入住的预约标记为「未到店」（不退款）"

    def add_arguments(self, parser):
        """支持 --dry-run：只预览会处理哪些单，不动数据库（演示/核对时用）。"""
        parser.add_argument("--dry-run", action="store_true", help="只列出待处理记录，不修改数据库")

    def handle(self, *args, **options):
        """查询出所有超期待入住单，逐条标记（或预览）。"""
        today = timezone.localdate()
        # 条件：状态仍是待入住，且入住日已经早于今天
        queryset = (
            Booking.objects.filter(status="pending", check_in__lt=today)
            .select_related("pet", "room")  # 提前 join，打印宠物名时不用再查一次库
            .order_by("check_in")
        )
        total = queryset.count()

        if not total:
            self.stdout.write(self.style.SUCCESS("没有超期未到店的预约，无需处理"))
            return

        for booking in queryset:
            if options["dry_run"]:
                # 预览模式：只打印，不调用 apply_no_show
                self.stdout.write(
                    "[待标记] #{} {} 入住 {} 金额 ¥{}".format(
                        booking.pk, booking.pet.name, booking.check_in, booking.amount
                    )
                )
            else:
                # 真正标记：策略函数内部会把状态改成 no_show、退款 0、扣款=订单金额
                apply_no_show(booking)
                self.stdout.write(
                    self.style.WARNING(
                        "已标记未到店 #{} {} 入住 {}，扣 ¥{}".format(
                            booking.pk, booking.pet.name, booking.check_in, booking.cancel_fee
                        )
                    )
                )

        if options["dry_run"]:
            self.stdout.write("共 {} 条待标记为未到店（当前为预览，未改库）".format(total))
        else:
            self.stdout.write(self.style.SUCCESS("共处理 {} 条".format(total)))
