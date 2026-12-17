@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Run setup.cmd once before starting the assistant.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" assistant.py
if errorlevel 1 (
    pause
    exit /b 1
)
exit /b 0
