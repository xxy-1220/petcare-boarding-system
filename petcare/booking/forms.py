"""店员开单用的 ModelForm：字段校验交给 Django，界面样式在这里统一挂上。"""

from django import forms

from archive.models import Pet, Room, ServiceType

from .models import Booking


class BookingForm(forms.ModelForm):
    """寄养预约表单（店员侧新建/编辑共用）。

    注意：days 与 amount 不在 fields 里 —— 它们由 Booking.save() 自动算，
    不允许人工填写，避免改错账。
    """

    class Meta:
        model = Booking
        fields = ["pet", "room", "service", "check_in", "check_out", "status"]
        widgets = {
            "pet": forms.Select(attrs={"class": "form-select"}),
            "room": forms.Select(attrs={"class": "form-select"}),
            "service": forms.Select(attrs={"class": "form-select"}),
            # type="date" 让浏览器弹出日期选择器（任务书要求"日期字段使用日期控件"）
            "check_in": forms.DateInput(attrs={"class": "form-control", "type": "date"}, format="%Y-%m-%d"),
            "check_out": forms.DateInput(attrs={"class": "form-control", "type": "date"}, format="%Y-%m-%d"),
            "status": forms.Select(attrs={"class": "form-select"}),
        }
        labels = {"check_in": "入住日期", "check_out": "离店日期"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        # 宠物下拉：把主人和手机号拼进显示文本，店员同名宠物时也能分清
        self.fields["pet"].queryset = Pet.objects.select_related("owner").all()
        self.fields["pet"].label_from_instance = lambda obj: f"{obj.name}（{obj.owner.name} {obj.owner.phone}）"
        self.fields["pet"].empty_label = "请选择宠物"

        # 房间可为空：洗护、接送这类按次服务不需要房间
        self.fields["room"].queryset = Room.objects.all()
        self.fields["room"].label_from_instance = lambda obj: f"{obj.code}（{obj.get_room_type_display()}）"
        self.fields["room"].empty_label = "暂不分配房间"

        # 服务下拉带单价与计价单位，避免店员选错服务算错钱
        self.fields["service"].queryset = ServiceType.objects.all()
        self.fields["service"].label_from_instance = lambda obj: f"{obj.name}（{obj.price}元/{obj.get_unit_display()}）"
        self.fields["service"].empty_label = "请选择服务项目"
