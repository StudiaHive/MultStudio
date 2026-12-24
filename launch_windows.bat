@echo off
cd /d "%~dp0"
chcp 65001 >nul
title МультСтудия
if not exist "%~dp0runtime\STAMP.txt" (
  echo Сборка ещё не сделана. Сейчас запустится install_windows.bat
  call "%~dp0install_windows.bat"
  if errorlevel 1 exit /b 1
)
set "PYTHONPATH=%~dp0"
set "PYTHONIOENCODING=utf-8"
set "HF_HOME=%~dp0models\cache"
set "PATH=%~dp0runtime\git\cmd;%~dp0runtime\python;%~dp0runtime\python\Scripts;%PATH%"
start "" "http://127.0.0.1:7865/"
"%~dp0runtime\python\python.exe" -m multstudio
if errorlevel 1 pause
