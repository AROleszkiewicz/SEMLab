@echo off
rem SEMLab on Windows with Python installed (python.org or Microsoft Store). First run installs the requirements.
rem   start-semlab.bat           this computer only
rem   start-semlab.bat --share   lab server (set SEMLAB_USERS=name:password,... first)
title SEMLab
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo First start: creating .venv ...
  py -3 -m venv .venv 2>nul || python -m venv .venv
)
if not exist ".venv\semlab-installed-1.0" (
  ".venv\Scripts\python.exe" -m pip install -q -r backend\requirements.txt || goto :fail
  echo ok> ".venv\semlab-installed-1.0"
)
".venv\Scripts\python.exe" backend\launch.py %*
if errorlevel 1 goto :fail
exit /b 0
:fail
echo SEMLab could not start. See the message above.
pause
