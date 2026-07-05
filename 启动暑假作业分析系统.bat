@echo off
chcp 65001 >nul
cd /d "%~dp0"
"C:\Users\yuntaoooli\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe" app\server.py
pause
