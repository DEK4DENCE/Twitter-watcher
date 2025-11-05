@echo off
cd /d "%~dp0"

REM Create venv if missing
if not exist "venv\Scripts\python.exe" (
  echo [setup] Creating Python venv...
  py -3 -m venv venv || (echo [error] Unable to create venv & pause & exit /b 1)
  call "venv\Scripts\python.exe" -m pip install --upgrade pip
  call "venv\Scripts\python.exe" -m pip install -r requirements.txt
)

REM Use pythonw to avoid console
set PYEXE=venv\Scripts\pythonw.exe
if not exist "%PYEXE%" set PYEXE=venv\Scripts\python.exe

start "" "%PYEXE%" "%~dp0gui.py"
