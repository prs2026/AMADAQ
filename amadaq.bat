@echo off
rem Starts AMADAQ. Options are passed on, for example: amadaq.bat --simulated
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Run setup.bat first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -m amadaq %*
if errorlevel 1 pause
