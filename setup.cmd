@echo off
setlocal
cd /d "%~dp0"
set "PY=.venv\Scripts\python.exe"
if exist "%PY%" goto install
python -c "import sys; sys.exit(sys.version_info[:2] < (3, 11))" >nul 2>&1
if errorlevel 1 goto launcher
python -m venv .venv
if errorlevel 1 goto failed
goto install

:launcher
py -3 -c "import sys; sys.exit(sys.version_info[:2] < (3, 11))" >nul 2>&1
if errorlevel 1 goto missing
py -3 -m venv .venv
if errorlevel 1 goto failed

:install
"%PY%" -c "import sys; sys.exit(sys.version_info[:2] < (3, 11))"
if errorlevel 1 goto missing
"%PY%" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto failed
"%PY%" -m pip check
if errorlevel 1 goto failed
"%PY%" -c "from assistant import create_app"
if errorlevel 1 goto failed
echo Setup complete. Run start.cmd to open the local dashboard.
if not defined CI pause
exit /b 0

:missing
echo Python 3.11+ is required. See README.md.
:failed
echo Setup failed. Check the messages above and try again.
if not defined CI pause
exit /b 1
