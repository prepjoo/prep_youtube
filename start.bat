@echo off
cd /d "%~dp0"
if exist .venv\Scripts\python.exe goto run
where py >nul 2>nul && (py -3 -m venv .venv) || (python -m venv .venv)
if not exist .venv\Scripts\python.exe (
  echo Python 3.10+ is required. Install it from https://www.python.org/downloads/ and run this again.
  pause
  exit /b 1
)
:run
.venv\Scripts\python.exe -m pip install -q -U --disable-pip-version-check -r requirements.txt
if errorlevel 1 (
  echo Install failed. Check your internet connection and run this again.
  pause
  exit /b 1
)
.venv\Scripts\python.exe server.py
pause
