"""档案层表单：4 个 ModelForm，字段校验交给 Django，样式在 widgets 里统一挂。

这些表单同时服务于「弹窗新增」和「弹窗编辑」——视图里传 instance 就是编辑，
不传就是新建，所以一个表单两用。
"""

from django import forms

from .models import Owner, Pet, Room, ServiceType


class OwnerForm(forms.ModelForm):
    """主人档案表单：姓名、手机号、住址。

    手机号格式与唯一性由模型字段上的 validators / unique 负责，
    这里只挂样式与占位提示。
    """

    class Meta:
        model = Owner
        fields = ["name", "phone", "address"]
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control", "placeholder": "如：张三"}),
            "phone": forms.TextInput(attrs={"class": "form-control", "placeholder": "11 位手机号"}),
            "address": forms.TextInput(attrs={"class": "form-control", "placeholder": "选填"}),
        }


class PetForm(forms.ModelForm):
    """宠物档案表单，含照片上传（FileField → request.FILES）。

    生日用 type="date" 让浏览器弹日期选择器；体重用 step=0.01 支持两位小数。
    """

    class Meta:
        model = Pet
        fields = ["owner", "name", "species", "breed", "birthday", "weight", "photo", "note"]
        widgets = {
            "owner": forms.Select(attrs={"class": "form-select"}),
            "name": forms.TextInput(attrs={"class": "form-control"}),
            "species": forms.Select(attrs={"class": "form-select"}),
            "breed": forms.TextInput(attrs={"class": "form-control", "placeholder": "如：布偶"}),
            "birthday": forms.DateInput(attrs={"class": "form-control", "type": "date"}, format="%Y-%m-%d"),
            "weight": forms.NumberInput(attrs={"class": "form-control", "step": "0.01", "min": "0"}),
            "note": forms.Textarea(attrs={"class": "form-control", "rows": 2, "placeholder": "选填"}),
        }
        labels = {"birthday": "出生日期", "weight": "体重（kg）"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # 主人下拉：动态查库而不是写死在字段上，避免 app 加载阶段就查表
        self.fields["owner"].queryset = Owner.objects.all()
        self.fields["owner"].empty_label = "请选择主人"


class RoomForm(forms.ModelForm):
    """房间表单。容量上限不在这里校验，由视图按"全店床位上限"动态判断。"""

    class Meta:
        model = Room
        fields = ["code", "room_type", "capacity", "note"]
        widgets = {
            "code": forms.TextInput(attrs={"class": "form-control", "placeholder": "如：CAT-01"}),
            "room_type": forms.Select(attrs={"class": "form-select"}),
            "capacity": forms.NumberInput(attrs={"class": "form-control", "min": "1"}),
            "note": forms.TextInput(attrs={"class": "form-control", "placeholder": "选填"}),
        }


class ServiceTypeForm(forms.ModelForm):
    """服务项目表单。unit 决定计价方式，选错会直接影响金额算法。"""

    class Meta:
        model = ServiceType
        fields = ["name", "price", "unit", "duration_hours"]
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control"}),
            "price": forms.NumberInput(attrs={"class": "form-control", "step": "0.01", "min": "0"}),
            "unit": forms.Select(attrs={"class": "form-select"}),
            "duration_hours": forms.NumberInput(attrs={"class": "form-control", "min": "1"}),
        }
