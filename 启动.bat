@echo off
chcp 65001 >nul
title 宠物寄养管理系统
cd /d "%~dp0petcare"

if not exist "%~dp0.venv\Scripts\python.exe" (
    echo 未找到虚拟环境 .venv，请先参考 README.md 创建并安装依赖
    pause
    exit /b 1
)

echo 正在启动宠物寄养管理系统 ...
echo 启动后请在浏览器打开 http://127.0.0.1:8000/login/
echo 账号 staff / 密码 petcare123
echo.
"%~dp0.venv\Scripts\python.exe" manage.py runserver 127.0.0.1:8000
pause
