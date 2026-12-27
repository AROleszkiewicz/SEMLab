@echo off
rem Nanoveris Studio on Windows with Python installed (python.org or Microsoft Store). First run installs the requirements.
rem   start-semlab.bat           this computer only
rem   start-semlab.bat --share   lab server (set SEMLAB_USERS=name:password,... first)
title Nanoveris Studio
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo First start: creating .venv ...
  py -3 -m venv .venv 2>nul || python -m venv .venv
)
if not exist ".venv\Scripts\python.exe" (
  echo Install Python 3.11 or newer from python.org, then run this launcher again.
  goto :fail
)
if not exist ".venv\semlab-requirements.txt" goto :install
fc /b "backend\requirements.txt" ".venv\semlab-requirements.txt" >nul 2>&1
if not errorlevel 1 goto :launch
:install
echo Installing Nanoveris Studio components. This requires internet access. Please wait...
".venv\Scripts\python.exe" -m pip install -r backend\requirements.txt || goto :fail
copy /y "backend\requirements.txt" ".venv\semlab-requirements.txt" >nul || goto :fail
:launch
".venv\Scripts\python.exe" backend\launch.py %*
if errorlevel 1 goto :fail
exit /b 0
:fail
echo Nanoveris Studio could not start. See the message above.
pause
exit /b 1
