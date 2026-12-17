"""初始化演示数据：店员账号 + 主人 / 宠物 / 房间 / 服务 / 预约 / 客户账号。

用法：python manage.py seed_demo
特点：全程用 get_or_create，**可以重复执行**，已存在的数据不会重复插入。
"""

import random
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.utils import timezone

from archive.models import Owner, Pet, Room, ServiceType
from booking.models import Booking
from core.models import StaffNotice
from core.notices import notify_customer_booking


def demo_phone(index: int) -> str:
    """按序号生成 11 位演示手机号：138 + 0000 + 4 位序号。"""
    return "1380000{:04d}".format(index)


class Command(BaseCommand):
    """一条命令把答辩演示所需的数据全部铺好。"""

    help = "初始化宠物寄养系统的演示数据（可重复执行，已存在的数据不会重复创建）"

    def handle(self, *args, **options):
        """按依赖顺序创建：账号 → 主人 → 宠物 → 房间 → 服务 → 预约 → 客户账号。"""
        User = get_user_model()

        # 1) 店员账号：staff / petcare123，同时是超级管理员（能进 /admin/）
        staff, created = User.objects.get_or_create(
            username="staff",
            defaults={"is_staff": True, "first_name": "前台", "last_name": "小林"},
        )
        if created:
            staff.set_password("petcare123")  # 密码必须用 set_password 走哈希，不能明文赋值
            staff.save()
            self.stdout.write(self.style.SUCCESS("创建店员账号 staff / petcare123"))
        else:
            self.stdout.write("店员账号已存在，跳过")

        # 2) 主人档案：4 位，手机号 13800000001 ~ 13800000004
        owners_data = [
            ("王芳", "成都市高新区天府三街 88 号"),
            ("李文博", "成都市武侯区科华路 12 号"),
            ("赵敏", "成都市成华区建设路 21 号"),
            ("孙悦", "成都市金牛区茶店子 3 号"),
        ]
        owners = []
        for index, (name, address) in enumerate(owners_data, start=1):
            phone = demo_phone(index)
            # 按手机号去重：重复执行时不会再建一遍
            owner, _ = Owner.objects.get_or_create(
                phone=phone, defaults={"name": name, "address": address}
            )
            owners.append(owner)
        self.stdout.write(f"主人档案：{Owner.objects.count()} 条")

        # 3) 宠物档案：8 只，第二位是主人索引（1-based，指向 owners 列表）
        pets_data = [
            ("团子", 1, "cat", "布偶", 4.5, "怕生，需要独立猫舍"),
            ("煤球", 1, "cat", "英短", 5.2, "爱睡觉，饭量大"),
            ("可乐", 2, "dog", "柯基", 12.4, "精力旺盛，需要多活动"),
            ("布丁", 2, "dog", "金毛", 28.6, "性格温顺，怕打雷"),
            ("大黄", 3, "dog", "中华田园犬", 18.2, "看家很凶，进笼要注意"),
            ("年糕", 3, "cat", "橘猫", 6.8, "正在减肥，控制零食"),
            ("咪咪", 4, "cat", "狸花", 4.1, "第一次寄养，需要多安抚"),
            ("豆豆", 4, "dog", "比熊", 5.6, "粘人，喜欢被抱着"),
        ]
        for name, owner_index, species, breed, weight, note in pets_data:
            if owner_index > len(owners):
                continue  # 越界保护：主人没建全就跳过
            # (主人, 宠物名) 是唯一键，天然去重
            Pet.objects.get_or_create(
                owner=owners[owner_index - 1],
                name=name,
                defaults={
                    "species": species,
                    "breed": breed,
                    # 体重是 DecimalField，用 Decimal(str(x)) 转，别用 float 直接塞
                    "weight": Decimal(str(weight)),
                    "note": note,
                },
            )
        self.stdout.write(f"宠物档案：{Pet.objects.count()} 条")

        # 4) 房间：6 间共 12 个床位（猫舍 2*2、小型犬 3+2、大型犬 2、隔离 1）
        rooms_data = [
            ("CAT-01", "cat", 2, "双层猫爬架"),
            ("CAT-02", "cat", 2, "靠窗，采光好"),
            ("DOG-S1", "small_dog", 3, "小型犬专用"),
            ("DOG-S2", "small_dog", 2, "临近活动区"),
            ("DOG-B1", "big_dog", 2, "大型犬单间"),
            ("ISO-01", "isolation", 1, "新入住隔离观察用"),
        ]
        for code, room_type, capacity, note in rooms_data:
            Room.objects.get_or_create(
                code=code, defaults={"room_type": room_type, "capacity": capacity, "note": note}
            )
        self.stdout.write(f"房间：{Room.objects.count()} 间")

        # 5) 服务项目：2 个按天（占床位）+ 3 个按次（不占床位）
        services_data = [
            ("标准寄养", 80, "day", 24),
            ("豪华单间寄养", 150, "day", 24),
            ("基础洗护", 60, "once", 2),
            ("精细美容", 120, "once", 3),
            ("宠物接送", 40, "once", 1),
        ]
        for name, price, unit, hours in services_data:
            ServiceType.objects.get_or_create(
                name=name,
                defaults={"price": Decimal(str(price)), "unit": unit, "duration_hours": hours},
            )
        self.stdout.write(f"服务项目：{ServiceType.objects.count()} 个")

        # 6) 历史预约：只有库里一条预约都没有时才批量生成（避免重复执行时越滚越多）
        if Booking.objects.exists():
            self.stdout.write("已有预约数据，跳过预约初始化")
        else:
            self._create_bookings(staff)
            self.stdout.write(f"预约记录：{Booking.objects.count()} 条")

        # 7) 演示用客户账号：只给前两位主人开号，另两位留作「老客户凭宠物名自助绑定」的演示素材
        self._create_customer_accounts(owners[:2])
        self._create_customer_demo_booking(owners[0])

        self.stdout.write(self.style.SUCCESS("演示数据初始化完成"))

    def _create_bookings(self, staff):
        """批量造 18 条历史预约，覆盖最近 6 个月与全部状态。"""
        random.seed(20261124)  # 固定随机种子：每次生成的演示数据完全一样，答辩时数据不"跑"
        pets = list(Pet.objects.all())
        # 排除隔离房：它不参与正常分房
        rooms = list(Room.objects.filter(room_type__in=["cat", "small_dog", "big_dog"]))
        services = list(ServiceType.objects.all())
        if not pets or not rooms or not services:
            return  # 基础数据没铺好就不造单，避免 NULL 外键

        today = timezone.localdate()
        statuses = ["done", "done", "staying", "pending", "done", "cancelled"]

        for index in range(18):
            # 用取模轮流分配宠物/服务/房间，让统计图有分布而不是集中在一个对象上
            pet = pets[index % len(pets)]
            service = services[index % len(services)]
            room = rooms[index % len(rooms)]

            # 把 18 条单摊到最近 6 个月，保证"月度折线图"有 6 个柱子
            month_offset = index % 6
            base = today.replace(day=1) - timedelta(days=30 * month_offset)
            check_in = base + timedelta(days=random.randint(1, 20))
            check_out = check_in + timedelta(days=random.randint(2, 6))

            booking = Booking.objects.create(
                pet=pet,
                room=room,
                service=service,
                check_in=check_in,
                check_out=check_out,
                status=statuses[index % len(statuses)],
                created_by=staff,
            )
            # created_at 是 auto_now_add 自动填的"现在"，这里要伪造历史时间，
            # 就只能用 queryset.update() 绕过 auto_now_add（update 不触发模型 save 钩子）
            stamp = timezone.make_aware(
                timezone.datetime(check_in.year, check_in.month, check_in.day, 10, 30)
            )
            Booking.objects.filter(pk=booking.pk).update(created_at=stamp)

    def _create_customer_accounts(self, owners):
        """给演示主人开客户账号：用户名用拼音，密码统一 petcare123，已绑定则跳过。"""
        User = get_user_model()
        accounts = [("wangfang", "王芳"), ("liwenbo", "李文博")]
        for index, (username, name) in enumerate(accounts):
            if index >= len(owners):
                break  # 主人不够就不建那么多号
            owner = owners[index]
            if owner.user_id:
                continue  # 已经绑过账号，跳过
            user = User.objects.filter(username=username).first()
            if user is None:
                user = User.objects.create_user(username=username, password="petcare123", first_name=name)
            owner.user = user
            owner.save(update_fields=["user"])  # 只更新一个字段，避免整行重写
        bound = Owner.objects.exclude(user=None).count()
        self.stdout.write(f"客户账号：{bound} 个主人已绑定登录账号")

    def _create_customer_demo_booking(self, owner):
        """造一条「客户自助提交、待门店确认」的预约，用来演示店员侧的待办提醒。"""
        if owner.user_id is None:
            return  # 没绑账号就不是"客户自助单"

        # 已经有这类单就不再造，只补提醒
        if Booking.objects.filter(
            pet__owner=owner, status="pending", created_by__owner_profile__isnull=False
        ).exists():
            self._backfill_notice()
            return

        today = timezone.localdate()
        check_in = today + timedelta(days=10)  # 放在 10 天后，保证不会超期未到店
        check_out = check_in + timedelta(days=4)

        # 挑一只在目标时间段没有未结束预约的宠物，避免和已有预约撞车（会被 clean() 拦住）
        busy_ids = (
            Booking.objects.filter(pet__owner=owner, check_in__lt=check_out, check_out__gt=check_in)
            .exclude(status__in=Booking.CLOSED_STATUS)
            .values_list("pet_id", flat=True)
        )
        pet = owner.pets.exclude(id__in=list(busy_ids)).first()
        if pet is None:
            return

        # 按物种选房型：猫→猫舍，狗→小型犬房（演示数据里的狗都不算超大型）
        room_type = "cat" if pet.species == "cat" else "small_dog"
        room = Room.objects.filter(room_type=room_type).order_by("code").first()
        service = ServiceType.objects.filter(name="标准寄养").first()
        if room is None or service is None:
            return

        Booking.objects.create(
            pet=pet,
            room=room,
            service=service,
            check_in=check_in,
            check_out=check_out,
            status="pending",
            created_by=owner.user,  # 经办人是客户账号 —— 店员侧据此识别"客户自助单"
        )
        self.stdout.write("已生成 1 条客户自助待确认预约（用于演示待办提醒）")

        booking = Booking.objects.filter(
            pet=pet, status="pending", created_by__owner_profile__isnull=False
        ).order_by("-id").first()
        if booking is not None:
            notify_customer_booking(booking)  # 给店员生成一条未读提醒（侧边栏角标会 +1）
            self.stdout.write("已生成 1 条未读的店员站内提醒")

    def _backfill_notice(self):
        """演示用：已存在客户自助预约但没有站内提醒时补一条。"""
        if StaffNotice.objects.exists():
            return  # 已经有提醒就不重复补
        booking = (
            Booking.objects.filter(status="pending", created_by__owner_profile__isnull=False)
            .order_by("-created_at")
            .first()
        )
        if booking is not None:
            notify_customer_booking(booking)
            self.stdout.write("已补 1 条未读的店员站内提醒")
