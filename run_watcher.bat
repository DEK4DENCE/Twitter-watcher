@echo off
setlocal ENABLEDELAYEDEXPANSION

REM --- Go to script folder ---
cd /d "%~dp0"

REM --- Create venv if missing ---
if not exist "venv\Scripts\python.exe" (
  echo [setup] Creating venv...
  py -3 -m venv venv
  if errorlevel 1 (
    echo [error] Python venv creation failed. Make sure Python is installed and "py" launcher works.
    pause
    exit /b 1
  )
  echo [setup] Installing requirements...
  call "venv\Scripts\python.exe" -m pip install --upgrade pip
  call "venv\Scripts\python.exe" -m pip install -r requirements.txt
)

REM --- Activate venv ---
call "venv\Scripts\activate.bat"

REM --- Ensure .env exists (create minimal if missing) ---
if not exist ".env" (
  echo [setup] .env not found, creating a minimal one...
  (
    echo WATCH_LIST=
    echo POLL_INTERVAL=45
    echo DB_PATH=./xwatcher.db
    echo DISCORD_WEBHOOK_URL=
    echo FLASK_HOST=0.0.0.0
    echo FLASK_PORT=8080
  ) > ".env"
)

echo.
echo ================== X Watcher ==================
echo Zadej X ucty (bez @), oddelene carkou. Priklad:
echo   HsakaTrades,trading_axe
echo.
set /p ACCOUNTS=WATCH_LIST= 

REM --- If user pressed Enter with nothing, keep existing WATCH_LIST ---
if "%ACCOUNTS%"=="" (
  for /f "usebackq tokens=1,* delims==" %%A in (`findstr /r /c:"^WATCH_LIST=" ".env"`) do (
    set ACCOUNTS=%%B
  )
  if "%ACCOUNTS%"=="" (
    echo [info] WATCH_LIST je prazdny. Zadej alespon jeden ucet.
    pause
    exit /b 1
  )
)

REM --- Update .env WATCH_LIST line in-place (PowerShell replace) ---
powershell -NoProfile -Command ^
  "$p = Get-Content '.env';" ^
  "$p = $p -replace '^WATCH_LIST=.*', 'WATCH_LIST=%ACCOUNTS%';" ^
  "$p | Set-Content '.env' -NoNewline"

REM --- Export for current process too ---
set "WATCH_LIST=%ACCOUNTS%"

echo.
echo [run] Sleduji: %WATCH_LIST%
echo [run] Spoustim bota...
echo.

REM --- Start watcher ---
python main.py
REM (ukonci se Ctrl+C)

endlocal
