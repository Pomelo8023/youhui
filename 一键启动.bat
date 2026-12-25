@echo off
chcp 65001 >nul
title 柚绘 - 本地AI短剧创作工具

echo ============================================
echo   柚绘 v2.2.0 - 本地AI短剧创作工具
echo ============================================
echo.

cd /d "%~dp0backend"

echo [1/2] 启动后端服务（内置 Python）...
start "柚绘后端" cmd /c ""%~dp0启动后端服务.bat""
timeout /t 6 /nobreak >nul

echo [2/2] 打开浏览器...
start http://127.0.0.1:8001/#/create

echo.
echo 启动完成！
echo 后端地址: http://127.0.0.1:8001
echo 前端地址: http://127.0.0.1:8001/#/create
echo.
echo 关闭此窗口不会停止后端，关闭"柚绘后端服务"窗口才会停止。
echo.
pause
