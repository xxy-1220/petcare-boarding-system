"""ASGI 部署入口（支持异步/WebSocket 的服务器用这个，本项目没用到异步）。

保留它是 startproject 的标准产物，删掉不影响运行，留着便于以后接异步。
"""

import os

from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "petcare.settings")

application = get_asgi_application()
