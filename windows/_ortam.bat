@echo off
rem Shared environment for every launcher script (called, not run directly).
call "%~dp0_dil.bat"
cd /d "%~dp0.."
set "ROOT=%CD%"
set "PY=%ROOT%\.venv\Scripts\python.exe"
if not defined TODO_PORT set "TODO_PORT=8765"
if not defined TODO_HOST set "TODO_HOST=127.0.0.1"
set "DJANGO_SETTINGS_MODULE=config.settings.dev"
set "DJANGO_DEBUG=True"
if not exist "%ROOT%\windows\logs" mkdir "%ROOT%\windows\logs"
exit /b 0
