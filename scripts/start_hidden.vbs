' LocalHub 开机自启启动器（由 install_autostart.ps1 生成到启动文件夹）
' 用 pythonw.exe 无黑窗运行后端服务
Option Explicit
Dim sh, py, app
py = "__PYTHONW__"
app = "__APPDIR__"
Set sh = CreateObject("WScript.Shell")
sh.CurrentDirectory = app
sh.Run """" & py & """ """ & app & "\server.py""", 0, False
