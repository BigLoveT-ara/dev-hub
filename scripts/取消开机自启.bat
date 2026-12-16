@echo off
REM LocalHub - remove autostart (double-click)
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0uninstall_autostart.ps1"
echo.
pause
