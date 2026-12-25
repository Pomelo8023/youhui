@echo off
chcp 65001 >nul
title 柚绘 - 放行手机访问（8001）
net session >nul 2>&1
if %errorlevel% neq 0 (
  echo 正在请求管理员权限...
  powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
  exit /b
)

echo ========================================
echo   给 Windows 防火墙放行 8001 端口
echo   （仅家庭/专用网络，公网不开放）
echo ========================================
echo.
netsh advfirewall firewall delete rule name="柚绘后端 8001" >nul 2>&1
netsh advfirewall firewall add rule name="柚绘后端 8001" dir=in action=allow protocol=TCP localport=8001 profile=private,domain
if %errorlevel% equ 0 (
  echo.
  echo [完成] 已放行 8001。手机连同一 WiFi 后访问：
  echo        http://%COMPUTERNAME%:8001
  echo   或看后端窗口里打印的 http://192.168.x.x:8001
) else (
  echo.
  echo [失败] 规则没加上，请确认已点“是”授予管理员权限。
)
echo.
pause
