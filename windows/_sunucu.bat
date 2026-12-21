@echo off
rem Internal: runs the Django server (started hidden by todo.vbs). Log: windows\logs\sunucu.log
call "%~dp0_ortam.bat"
"%PY%" "%ROOT%\manage.py" runserver %TODO_HOST%:%TODO_PORT% --noreload >> "%ROOT%\windows\logs\sunucu.log" 2>&1
