"""客户中心表单：注册、登录、资料、宠物、预约。

这里最值钱的不是字段定义，而是两道业务校验：
1) 注册的「老客户归属验证」—— 光知道手机号不能认领别人的档案，还得知道宠物名；
2) 预约的「宠物/日期」校验 —— 客户只能给自己的宠物下单，且日期必须合理。
"""

from django import forms
from django.contrib.auth.models import User
from django.utils import timezone

from archive.models import Owner, Pet, ServiceType, phone_validator
from booking.models import Booking


class CustomerRegisterForm(forms.Form):
    """客户自助注册。

    三种情况：
    - 手机号门店没登记过 → 新建一份主人档案
    - 手机号已有档案但没绑账号 → 必须填对一只名下宠物名，才算认领成功（老客户）
    - 手机号已绑账号 → 拒绝，提示直接登录
    """

    username = forms.CharField(
        label="登录账号",
        max_length=30,
        min_length=3,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "3-30 位，如 wangfang"}),
        error_messages={"min_length": "账号至少 3 个字符"},
    )
    password = forms.CharField(
        label="登录密码",
        min_length=6,
        widget=forms.PasswordInput(attrs={"class": "form-control", "placeholder": "至少 6 位"}),
        error_messages={"min_length": "密码至少 6 位"},
    )
    password2 = forms.CharField(
        label="确认密码",
        widget=forms.PasswordInput(attrs={"class": "form-control", "placeholder": "再输入一次密码"}),
    )
    name = forms.CharField(
        label="您的姓名",
        max_length=20,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "如 王芳"}),
    )
    phone = forms.CharField(
        label="手机号",
        max_length=11,
        validators=[phone_validator],  # 与档案层同一个手机号规则
        widget=forms.TextInput(attrs={"class": "form-control", "maxlength": "11", "placeholder": "门店登记时留的手机号"}),
    )
    address = forms.CharField(
        label="住址（选填）",
        required=False,
        max_length=100,
        widget=forms.TextInput(
            attrs={"class": "form-control", "placeholder": "如 成都市高新区天府三街 88 号"}
        ),
        help_text="上门接送服务需要用到，注册后也可以在「我的资料」里补充或修改",
    )
    pet_name = forms.CharField(
        label="已在店登记的宠物名",
        required=False,
        max_length=20,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "老客户请填一只名下宠物的名字"}),
        help_text="手机号在门店已有档案时，需填一只该手机号名下的宠物名做归属验证",
    )

    def clean_username(self):
        """账号不能重复（单字段校验，出错挂到 username 上）。"""
        username = self.cleaned_data["username"].strip()
        if User.objects.filter(username=username).exists():
            raise forms.ValidationError("该登录账号已被占用，换一个试试")
        return username

    def clean(self):
        """表单级校验：两次密码一致 + 老客户归属验证。

        归属验证的判断顺序很关键：
        先看手机号有没有档案 → 有档案再看是否已绑账号 → 没绑账号就要求宠物名匹配。
        全程不提示"这个手机号存在"，只用"请填宠物名"来引导，避免泄露客户手机号是否在库。
        """
        cleaned = super().clean()
        password, password2 = cleaned.get("password"), cleaned.get("password2")
        if password and password2 and password != password2:
            self.add_error("password2", "两次输入的密码不一致")

        phone = cleaned.get("phone")
        pet_name = (cleaned.get("pet_name") or "").strip()
        if phone:
            owner = Owner.objects.filter(phone=phone).first()
            if owner is not None:
                if owner.user_id:
                    # 已有账号：不允许再注册一个（一个手机号只能一个账号）
                    self.add_error("phone", "该手机号已注册，请直接登录")
                elif not pet_name:
                    # 有档案但没绑账号：必须填宠物名验证，防止冒领
                    self.add_error("pet_name", "该手机号在门店已有档案，请填写一只名下宠物的名字用于验证")
                elif not owner.pets.filter(name=pet_name).exists():
                    # 宠物名对不上：说明不是这家人
                    self.add_error("pet_name", "该手机号名下没有这只宠物，请核对后重填")
        return cleaned


class CustomerLoginForm(forms.Form):
    """客户登录表单。

    验证码只做格式校验（4 位），真正的比对在视图里做 ——
    因为要比对的是 session 里存的那一份，表单拿不到 session。
    """

    username = forms.CharField(
        label="登录账号", widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "注册时填的账号"})
    )
    password = forms.CharField(
        label="密码", widget=forms.PasswordInput(attrs={"class": "form-control", "placeholder": "登录密码"})
    )
    captcha = forms.CharField(
        label="验证码",
        max_length=4,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "输入图中字符"}),
    )


class CustomerProfileForm(forms.Form):
    """客户资料维护：手机号是归属验证的凭据，只允许门店改，所以这里不放手机号字段。"""

    name = forms.CharField(
        label="主人姓名",
        max_length=20,
        widget=forms.TextInput(attrs={"class": "form-control"}),
    )
    address = forms.CharField(
        label="住址",
        required=False,  # 选填：注册时没填的老客户可以先不填
        max_length=100,
        widget=forms.TextInput(
            attrs={"class": "form-control", "placeholder": "如 成都市高新区天府三街 88 号"}
        ),
        help_text="用于上门接送服务，请填可以找到你的详细地址",
    )


class CustomerPetForm(forms.ModelForm):
    """客户自助维护宠物档案（不含 owner 字段，主人由视图强制指定）。"""

    class Meta:
        model = Pet
        fields = ["name", "species", "breed", "birthday", "weight", "photo", "note"]
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control", "placeholder": "如 团子"}),
            "species": forms.Select(attrs={"class": "form-select"}),
            "breed": forms.TextInput(attrs={"class": "form-control", "placeholder": "如 英短 / 金毛"}),
            "birthday": forms.DateInput(attrs={"class": "form-control", "type": "date"}),
            "weight": forms.NumberInput(attrs={"class": "form-control", "step": "0.01", "placeholder": "如 4.5"}),
            "photo": forms.ClearableFileInput(attrs={"class": "form-control"}),
            "note": forms.TextInput(attrs={"class": "form-control", "placeholder": "如 怕生、对鱼过敏"}),
        }

    def __init__(self, *args, owner=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.owner = owner  # 由视图传进来，供 clean_name 判断"自己名下"有没有重名

    def clean_name(self):
        """同名宠物校验（模型层有唯一约束，这里提前给出友好提示）。"""
        name = self.cleaned_data["name"].strip()
        queryset = Pet.objects.filter(owner=self.owner, name=name)
        if self.instance.pk:
            # 编辑自己时要把自己排除掉，不然改个品种都会报"重名"
            queryset = queryset.exclude(pk=self.instance.pk)
        if queryset.exists():
            raise forms.ValidationError("您的名下已经有一只叫这个名字的宠物了")
        return name


class CustomerBookingForm(forms.Form):
    """客户自助预约表单（不是 ModelForm，因为房间由系统自动分配、金额自动算）。

    安全要点：pet 的 queryset 在 __init__ 里被限死为"自己的宠物"，
    所以就算前端伪造了别人的 pet id，也会在校验阶段被拒。
    """

    pet = forms.ModelChoiceField(
        queryset=Pet.objects.none(), label="选择宠物", widget=forms.Select(attrs={"class": "form-select"})
    )
    service = forms.ModelChoiceField(
        queryset=ServiceType.objects.all(), label="服务项目", widget=forms.Select(attrs={"class": "form-select"})
    )
    check_in = forms.DateField(label="入住日期", widget=forms.DateInput(attrs={"class": "form-control", "type": "date"}))
    check_out = forms.DateField(label="离店日期", widget=forms.DateInput(attrs={"class": "form-control", "type": "date"}))

    def __init__(self, *args, owner=None, **kwargs):
        super().__init__(*args, **kwargs)
        if owner is not None:
            # 关键的一行：客户只能选自己名下宠物，避免越权下单
            self.fields["pet"].queryset = owner.pets.all().order_by("name")

    def clean(self):
        """日期校验：离店必须晚于入住，且不能订过去的日期。"""
        cleaned = super().clean()
        check_in, check_out = cleaned.get("check_in"), cleaned.get("check_out")
        if check_in and check_out:
            if check_out <= check_in:
                self.add_error("check_out", "离店日期必须晚于入住日期")
            elif check_in < timezone.localdate():
                self.add_error("check_in", "入住日期不能早于今天")
        return cleaned
