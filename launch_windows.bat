@echo off
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
set PYTHONPATH=%~dp0
where py >nul 2>&1 && (py -3 -m multstudio) || (python -m multstudio)
