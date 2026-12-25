' 柚绘后端服务启动脚本
Option Explicit

Dim WshShell
Dim workDir
Dim cmd

Set WshShell = CreateObject("WScript.Shell")

workDir = "C:\Users\Pomelo\Downloads\项目\项目\柚绘\backend"

WshShell.CurrentDirectory = workDir

cmd = "python main.py"

' 0 = 隐藏窗口, False = 不等待程序结束
WshShell.Run cmd, 0, False
