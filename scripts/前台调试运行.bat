@echo off
REM LocalHub - run in foreground for debugging (Ctrl+C to stop)
cd /d "%~dp0.."
python server.py
pause
