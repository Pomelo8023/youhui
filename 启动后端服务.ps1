# 柚绘后端服务启动脚本（PowerShell）
$workDir = "C:\Users\Pomelo\Downloads\项目\项目\柚绘\backend"

Set-Location $workDir
Start-Process python -ArgumentList "main.py" -WindowStyle Hidden -WorkingDirectory $workDir

Write-Host "柚绘后端服务已启动！"
Write-Host "访问地址: http://127.0.0.1:8001"
Write-Host "API文档: http://127.0.0.1:8001/docs"
