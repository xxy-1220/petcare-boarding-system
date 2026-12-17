"""
Django settings for petcare project.
宠物寄养管理系统 —— 全项目配置中心。

答辩时重点看这几段：
1. _load_env：为什么数据库密码不写在代码里，而是走 .env
2. MIDDLEWARE：两个自定义中间件（登录拦截 + 角色隔离）
3. DATABASES：MySQL 8.0 + utf8mb4 的原因
4. 末尾的门店上限与取消政策：业务规则做成可配置项
"""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent  # 项目根目录（petcare/）


def _load_env(path: Path) -> None:
    """极简 .env 读取，避免额外依赖（python-dotenv）。

    只处理 KEY=VALUE 行，跳过空行与 # 注释；
    用 setdefault 而不是直接赋值 —— 系统中已存在的环境变量优先，便于临时覆盖。
    """
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip())


_load_env(BASE_DIR / ".env")  # 数据库账号密码、门店上限都在这里

# 开发用固定密钥（生产必须改成随机值并放进环境变量）
SECRET_KEY = "django-insecure-7j)2c*5o$g2$%$k)r$jdcfttgfz^&c-35=^dxv@jfgw+&ii^au"

DEBUG = True  # 开发阶段打开，页面上能看到详细错误栈；上线必须关

ALLOWED_HOSTS = ["127.0.0.1", "localhost"]

# 6 个 Django 内置应用 + 5 个自建业务应用
INSTALLED_APPS = [
    "django.contrib.admin",       # 后台管理
    "django.contrib.auth",        # 用户与权限
    "django.contrib.contenttypes",  # 模型元数据（auth 依赖它）
    "django.contrib.sessions",    # 会话（登录状态靠它）
    "django.contrib.messages",    # 站内提示消息
    "django.contrib.staticfiles", # 静态资源
    "core",     # 公共层：统一响应、分页、验证码、消息提醒、登录拦截
    "archive",  # 档案层：主人/宠物/房间/服务项目
    "booking",  # 业务层：预约单、容量计算、取消政策
    "stats",    # 统计层：4 个聚合接口
    "portal",   # 客户层：客户注册登录与自助预约
]

# 请求经过的中间件顺序（自上而下），两个自建的排在认证之后
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",       # 表单/接口的 CSRF 防护
    "django.contrib.auth.middleware.AuthenticationMiddleware",  # 先把 request.user 准备好
    "core.middleware.LoginRequiredMiddleware",  # 除白名单外全部要求登录（白名单见 LOGIN_EXEMPT_PATHS）
    "core.middleware.RoleGuardMiddleware",      # 店员/客户两套入口不许串门
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "petcare.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],  # 模板统一放在项目根的 templates/
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "core.context_processors.staff_alerts",  # 每个页面都能拿到未读提醒数（侧边栏角标）
            ],
        },
    },
]

WSGI_APPLICATION = "petcare.wsgi.application"

# 数据库引擎可切换：默认 MySQL（生产/演示用），sqlite 仅供本地无 MySQL 时临时自测
DB_ENGINE = os.environ.get("PET_DB_ENGINE", "mysql").strip().lower()

if DB_ENGINE == "sqlite":
    # 本地无 MySQL 密码时的临时降级方案，仅用于开发自测
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.mysql",
            "NAME": os.environ.get("PET_DB_NAME", "petsitter"),
            "USER": os.environ.get("PET_DB_USER", "root"),
            # 密码不硬编码，来自 .env —— 代码可以提交，密码不进 git
            "PASSWORD": os.environ.get("PET_DB_PASSWORD", ""),
            "HOST": os.environ.get("PET_DB_HOST", "127.0.0.1"),
            "PORT": os.environ.get("PET_DB_PORT", "3306"),
            "OPTIONS": {
                "charset": "utf8mb4",  # 支持 emoji 与生僻字（utf8 在 MySQL 里是三字节，存不了 emoji）
                # 严格模式：非法数据直接报错而不是悄悄截断，宁可失败也不要脏数据
                "init_command": "SET sql_mode='STRICT_TRANS_TABLES'",
            },
        }
    }

# Django 自带 4 条密码强度校验（太短/太常见/纯数字/与账号太像都会被拒）
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "zh-hans"      # 中文界面与中文表单错误提示
TIME_ZONE = "Asia/Shanghai"    # 时区：本系统所有日期都按北京时间
USE_I18N = True
USE_TZ = True                  # 数据库存 UTC，展示按 TIME_ZONE 转 —— 所以代码里要用 timezone.localdate()

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"  # 主键用 bigint 自增

STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]  # CSS/JS/图标全部本地文件，不依赖 CDN

MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"  # 宠物照片上传到这里

LOGIN_URL = "/login/"  # 未登录时跳转的页面（店员入口）

# ---------- 登录白名单 ----------
# LoginRequiredMiddleware 只放行这些前缀，其余一律先登录。
# 单独放 /portal/login/ 和 /portal/register/，因为客户页面的路径不同。
LOGIN_EXEMPT_PATHS = [
    "/login/",
    "/logout/",
    "/captcha/",
    "/query/",
    "/api/public/",
    "/portal/login/",
    "/portal/register/",
    "/static/",
    "/media/",
    "/admin/",
]

# ---------- 门店规模上限（防止无限扩房变相扩容） ----------
# 可在 .env 中用 PET_MAX_ROOMS / PET_MAX_CAPACITY / PET_MAX_BOOKINGS 覆盖
MAX_ROOM_COUNT = int(os.environ.get("PET_MAX_ROOMS", "8"))       # 房间数上限
MAX_TOTAL_CAPACITY = int(os.environ.get("PET_MAX_CAPACITY", "15"))  # 全店总床位上限

# 未完成预约总数上限（待入住 + 在住，且离店日在今天之后的单）
# 床位是按「日期区间」占的，这个上限防的是预约扎堆堆积
MAX_ACTIVE_BOOKINGS = int(os.environ.get("PET_MAX_BOOKINGS", "24"))

# 取消政策：入住日 0 点往前推这么多小时，之前取消全额退，之后不退
FREE_CANCEL_HOURS = int(os.environ.get("PET_FREE_CANCEL_HOURS", "24"))

# 会话保留 8 小时；关浏览器不立即失效（方便演示时反复打开）
SESSION_COOKIE_AGE = 60 * 60 * 8
SESSION_EXPIRE_AT_BROWSER_CLOSE = False

# 邮件后端先指向控制台（不发真邮件），后续要发验证码/通知可替换为 SMTP
MAILERS = {
    "default": {
        "BACKEND": "django.core.mail.backends.console.EmailBackend",
    },
}
