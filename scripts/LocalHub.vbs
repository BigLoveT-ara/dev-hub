' LocalHub autostart launcher - hidden window (generated for this machine)
Option Explicit
Dim sh, py, app
py = "C:\Users\suyuh\.workbuddy\binaries\python\versions\3.13.12\pythonw.exe"
app = "D:\software\local-hub"
Set sh = CreateObject("WScript.Shell")
sh.CurrentDirectory = app
sh.Run """" & py & """ """ & app & "\server.py""", 0, False
