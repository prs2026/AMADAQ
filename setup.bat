@echo off
rem Makes .venv in this folder and installs every Python package AMADAQ needs. Safe to run again.
setlocal
cd /d "%~dp0"

set "PY="
for %%P in ("py -3" "python") do if not defined PY (
  %%~P -c "import sys, tkinter; sys.exit(sys.version_info < (3, 10) or sys.maxsize < 2**32)" >nul 2>&1 && set "PY=%%~P"
)
if not defined PY (
  echo AMADAQ needs 64-bit Python 3.10 or newer, with tkinter. Get it from https://www.python.org/downloads/
  echo Then run setup.bat again.
  goto failed
)

%PY% -m venv .venv || goto failed
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt || goto failed
".venv\Scripts\python.exe" -c "import numpy, matplotlib.backends.backend_tkagg, usb1, nidaqmx, amadaq.app" || goto failed

echo.
echo AMADAQ is installed. Double-click amadaq.bat to start it.
echo The cDAQ and the DAQPad-6016 each need one more step the first time: see README.md.
if not defined AMADAQ_NO_PAUSE pause
exit /b 0

:failed
echo.
echo Setup did not finish.
if not defined AMADAQ_NO_PAUSE pause
exit /b 1
