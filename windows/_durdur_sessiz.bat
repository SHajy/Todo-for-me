@echo off
rem Internal: stops the server and the worker of THIS installation, silently.
call "%~dp0_ortam.bat"
for /f "tokens=5" %%p in ('netstat -ano ^| findstr /r /c:":%TODO_PORT% .*LISTENING"') do taskkill /PID %%p /T /F >nul 2>nul
powershell -NoProfile -ExecutionPolicy Bypass -Command "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*qcluster*' -and $_.CommandLine -like ('*' + $env:ROOT + '*') } | ForEach-Object { taskkill /PID $_.ProcessId /T /F | Out-Null }" >nul 2>nul
exit /b 0
