"""客户预约用的房间分配与费用预估（三个纯函数，不碰数据库写入）。

放在这里而不是写在视图里，是因为这几个算法被多处复用：
客户预约提交、客户主页房位、预约页实时余量。
"""

from archive.models import Room
from booking.models import Booking


def pick_room(pet, check_in, check_out):
    """按物种/体重挑一间该时段还有空位的房，挑不到返回 None。

    策略：
    - 猫 → 只找猫舍
    - 狗：体重 ≥15kg 优先大型犬房，<15kg 优先小型犬房；首选房型满了再退而求其次
      （体重没填按 0 处理，走小房优先）
    """
    if pet.species == "cat":
        types = ["cat"]
    else:
        weight = float(pet.weight or 0)
        # 大型犬优先大房，小房也兜底（体重没填的按小房优先）
        types = ["big_dog", "small_dog"] if weight >= 15 else ["small_dog", "big_dog"]

    for room_type in types:
        for room in Room.objects.filter(room_type=room_type, capacity__gt=0).order_by("code"):
            # 这间房在该时段已被占用几个位置（待入住也算占，所以不会超卖）
            used = (
                Booking.objects.exclude(status__in=Booking.CLOSED_STATUS)
                .filter(room=room, check_in__lt=check_out, check_out__gt=check_in)
                .count()
            )
            if used < room.capacity:
                return room
    return None


def estimate_amount(service, check_in, check_out):
    """预估金额，供页面实时提示。

    口径必须和 Booking.save() 一致，否则页面显示的钱和库里存的钱会对不上。
    """
    days = max(1, (check_out - check_in).days) if check_in and check_out else 1
    return service.price * days if service.unit == "day" else service.price


def availability_for(check_in, check_out):
    """统计某日期区间各房型的余位（隔离房不计入对外余位）。

    算法：对每间房算 max(容量 - 该时段占用, 0) 再累加，
    所以"这间被占满、那间还空着"也能正确给出总数。
    返回 {'rooms': [{type,label,total,remaining}], 'total', 'remaining'}。
    """
    rows = []
    for room_type, label in Room.ROOM_TYPE_CHOICES:
        if room_type == "isolation":
            continue  # 隔离房是内部观察用，不对外卖
        rooms = list(Room.objects.filter(room_type=room_type))
        total = sum(room.capacity for room in rooms)
        remaining = 0
        for room in rooms:
            # 与 pick_room 完全相同的重叠判断：start < 别人end 且 end > 别人start
            used = (
                Booking.objects.exclude(status__in=Booking.CLOSED_STATUS)
                .filter(room=room, check_in__lt=check_out, check_out__gt=check_in)
                .count()
            )
            remaining += max(room.capacity - used, 0)  # 单间超卖（历史脏数据）时不让余位变负
        rows.append({"type": room_type, "label": label, "total": total, "remaining": remaining})

    return {
        "rooms": rows,
        "total": sum(row["total"] for row in rows),
        "remaining": sum(row["remaining"] for row in rows),
    }
