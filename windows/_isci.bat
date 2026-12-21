@echo off
rem Internal: background worker (reminders, e-mail polling, backups, device sync). Started hidden by todo.vbs.
call "%~dp0_ortam.bat"
"%PY%" "%ROOT%\manage.py" qcluster >> "%ROOT%\windows\logs\isci.log" 2>&1
