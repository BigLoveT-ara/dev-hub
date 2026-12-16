@echo off
REM LocalHub - stop backend service
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0stop_server.ps1"
echo.
pause
