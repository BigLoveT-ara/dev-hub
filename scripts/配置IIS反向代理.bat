@echo off
REM LocalHub - configure IIS reverse proxy (needs administrator)
net session >nul 2>&1
if errorlevel 1 (
  echo [ERROR] Please right-click this file and choose "Run as administrator".
  pause
  exit /b 1
)
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup_iis.ps1"
echo.
pause
