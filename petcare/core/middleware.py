"""认证与角色中间件：店员区 / 客户区两套入口互不串门。

在 settings.MIDDLEWARE 里的顺序是：AuthenticationMiddleware → LoginRequired → RoleGuard
（见 settings.py:46-56）。顺序不能换：角色判断要用到 request.user，
所以必须在认证之后。
"""

from django.conf import settings
from django.contrib.auth.views import redirect_to_login
from django.shortcuts import redirect


class LoginRequiredMiddleware:
    """未登录访问受保护页面 → 强制跳登录页（白名单除外）。"""

    def __init__(self, get_response):
        self.get_response = get_response
        # 白名单在 settings.LOGIN_EXEMPT_PATHS 里维护：登录、验证码、公开查询、静态文件、admin
        self.exempt = tuple(getattr(settings, "LOGIN_EXEMPT_PATHS", ()))

    def __call__(self, request):
        path = request.path_info
        if not request.user.is_authenticated and not path.startswith(self.exempt):
            # 客户区的路径去客户登录页，其余（店员区）去店员登录页
            login_url = "/portal/login/" if path.startswith("/portal/") else settings.LOGIN_URL
            # 带上原始地址 ?next=...，登录成功后能回到原来想去的页面
            return redirect_to_login(request.get_full_path(), login_url)
        return self.get_response(request)


class RoleGuardMiddleware:
    """登录之后的角色隔离：客户只能待在 /portal/，店员不能混进客户界面。"""

    # 这些前缀两边都能访问：静态资源、媒体文件、免登录查询页、验证码、admin
    PUBLIC_PREFIXES = ("/static/", "/media/", "/query/", "/captcha/", "/admin/")

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = request.user
        if user.is_authenticated:
            path = request.path_info
            # 客户 = 不是员工，且绑定了主人档案（owner_profile 是 Owner.user 的反向关联）
            is_customer = (not user.is_staff) and getattr(user, "owner_profile", None) is not None

            # 客户跑出客户区（去 /pets/ 这类店员页）→ 弹回客户主页
            if is_customer and not path.startswith("/portal/") and not path.startswith(self.PUBLIC_PREFIXES):
                return redirect("/portal/")

            # 店员（或没绑档案的账号）混进客户区 → 弹回店员首页；登录/注册页放行
            if not is_customer and path.startswith("/portal/") and not path.startswith(
                ("/portal/login/", "/portal/register/")
            ):
                return redirect("/")

        return self.get_response(request)
