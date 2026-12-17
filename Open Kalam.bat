@echo off
cd /d "%~dp0"
start "" ".venv\Scripts\pythonw.exe" "kalam_service.pyw"
".venv\Scripts\python.exe" -c "import kalam_manager as m, time; [time.sleep(0.3) for _ in range(25) if not m.is_server_running()]"
start "" "http://127.0.0.1:5000/"
