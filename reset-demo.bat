@echo off
setlocal
cd /d "%~dp0"
title DorkLab - reset demo data
if not exist "venv\Scripts\python.exe" (
  echo Run start.bat once first.
  pause
  exit /b 1
)
echo This deletes ALL accounts, history and saved queries, then creates a fresh demo account.
set /p ANSWER=Type YES to continue: 
if /i not "%ANSWER%"=="YES" exit /b 0
del /q "instance\dorklab.db" "instance\dorklab.db-wal" "instance\dorklab.db-shm" 2>nul
"venv\Scripts\python.exe" seed.py --demo
echo Done. Now run start.bat.
pause
