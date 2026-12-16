@echo off
REM LocalHub - install autostart (double-click)
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0install_autostart.ps1"
echo.
pause
