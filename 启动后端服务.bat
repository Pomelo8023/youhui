@echo off
chcp 65001 >nul
title 柚绘后端服务（常驻）
setlocal
set "ROOT=%~dp0"
set "PY=%ROOT%python_env\python.exe"
cd /d "%ROOT%backend"

echo ========================================
echo   柚绘后端服务启动中...
echo   解释器：%PY%
echo ========================================
echo.

if not exist "%PY%" (
  echo [错误] 找不到内置 Python：%PY%
  echo 请确认 python_env 目录完整。
  pause
  exit /b 1
)

:loop
rem 清理占用 8001 端口的旧进程，避免连到别的服务
for /f "tokens=5" %%p in ('netstat -ano ^| findstr /r /c:"LISTENING" ^| findstr ":8001 "') do (
  echo [%time%] 结束占用 8001 端口的进程 %%p
  taskkill /f /pid %%p >nul 2>nul
)
echo [%time%] 启动后端服务...
"%PY%" main.py
echo.
echo [%time%] 服务已退出，5 秒后自动重启...
echo （按 Ctrl+C 停止）
timeout /t 5 /nobreak >nul
goto loop
