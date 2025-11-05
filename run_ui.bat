@echo off
cd /d "%~dp0"
if not exist "venv\Scripts\python.exe" (
  echo [error] Nejdrive spust run_watcher.bat (ten vytvori venv a nainstaluje knihovny).
  pause
  exit /b 1
)
call "venv\Scripts\activate.bat"
python webapp.py
