"""WSGI 部署入口（生产环境用 gunicorn/uWSGI 时加载这里的 application）。

开发时 `manage.py runserver` 走的是 Django 自带的轻量服务器，
线上部署时由 WSGI 服务器调用本文件的 `application` 对象。
"""

import os

from django.core.wsgi import get_wsgi_application

# 告诉 Django 用哪份配置文件（petcare/settings.py）
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "petcare.settings")

# WSGI 服务器约定的入口变量名就叫 application
application = get_wsgi_application()
