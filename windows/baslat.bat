@echo off
call "%~dp0_ortam.bat"
if not exist "%PY%" (
  echo %M_NOSETUP%
  pause
  exit /b 1
)
if /i "%~1"=="lan" (
  rem Reachable from your phone on the same Wi-Fi (allow Python in Windows Firewall when asked).
  set "TODO_HOST=0.0.0.0"
  set "ALLOWED_HOSTS=*"
)
echo %M_STARTING%
start "" wscript.exe //nologo "%~dp0todo.vbs"
exit /b 0
