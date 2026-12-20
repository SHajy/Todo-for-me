@echo off
call "%~dp0_ortam.bat"
set "FOUND="
for /f "tokens=5" %%p in ('netstat -ano ^| findstr /r /c:":%TODO_PORT% .*LISTENING"') do (
  taskkill /PID %%p /F >nul 2>nul && set "FOUND=1"
)
if defined FOUND (echo %M_STOPPED%) else (echo %M_NOTRUNNING%)
timeout /t 2 >nul
exit /b 0
