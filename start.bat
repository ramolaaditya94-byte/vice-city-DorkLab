@echo off
setlocal
cd /d "%~dp0"
title DorkLab
echo.
echo   DorkLab - Advanced Google Dorking Panel
echo   ---------------------------------------
echo.

set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY (
  where python >nul 2>nul && set "PY=python"
)
if not defined PY goto nopython
%PY% -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul
if errorlevel 1 goto nopython

if not exist "venv\Scripts\python.exe" (
  echo   [1/3] Creating the virtual environment. First run only...
  %PY% -m venv venv
  if errorlevel 1 goto nopython
) else (
  echo   [1/3] Virtual environment found.
)

echo   [2/3] Checking packages. The first run downloads them and takes about a minute...
"venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q -r requirements.txt
if errorlevel 1 goto pipfail

if not exist "instance\dorklab.db" (
  echo   [3/3] Creating the database and the demo account...
  "venv\Scripts\python.exe" seed.py --demo
) else (
  echo   [3/3] Database found.
)

set "DORKLAB_OPEN_BROWSER=1"
"venv\Scripts\python.exe" app.py
echo.
echo   DorkLab has stopped.
pause
exit /b 0

:nopython
echo.
echo   Python 3.10 or newer was not found.
echo   Install it from https://www.python.org/downloads/
echo   and tick "Add python.exe to PATH" on the first screen of the installer.
echo.
pause
exit /b 1

:pipfail
echo.
echo   Installing the packages failed.
echo   Connect to the internet once, then run start.bat again.
echo.
pause
exit /b 1
