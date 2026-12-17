#!/usr/bin/env python
"""Django 命令行统一入口。

所有 `python manage.py xxx` 命令（runserver / migrate / seed_demo / mark_no_show ...）
最终都从这里进来，被 execute_from_command_line 分发到对应的子命令。
"""

import os
import sys


def main():
    """设置默认配置文件，然后把命令行参数交给 Django 的命令分发器。"""
    # 允许外部用环境变量覆盖配置文件（默认就是本项目的 petcare.settings）
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "petcare.settings")
    try:
        from django.core.management import execute_from_command_line
    except ImportError as exc:
        # 常见原因：没激活虚拟环境、或在不带 Django 的解释器下运行
        raise ImportError(
            "Couldn't import Django. Are you sure it's installed and "
            "available on your PYTHONPATH environment variable? Did you "
            "forget to activate a virtual environment?"
        ) from exc
    # sys.argv 形如 ["manage.py", "runserver", "127.0.0.1:8000"]
    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()
