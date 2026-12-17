@echo off
cd /d "%~dp0"
echo Starting Kalam Blog Platform at http://127.0.0.1:5000 ...
".venv\Scripts\python.exe" -m kalam.wsgi
pause
