@echo off
setlocal
call "%~dp0_ortam.bat"

set "SYSPY="
where py >nul 2>nul && set "SYSPY=py -3"
if not defined SYSPY where python >nul 2>nul && set "SYSPY=python"
if not defined SYSPY (
  echo %M_NOPY%
  pause
  exit /b 1
)

if not exist "%PY%" (
  echo %M_VENV%
  %SYSPY% -m venv "%ROOT%\.venv" || (pause & exit /b 1)
)
echo %M_PIP%
rem pip upgrade skipped (offline install)
"%PY%" -m pip install --no-index --find-links "%ROOT%\windows\wheels" -r "%ROOT%\requirements.txt" >nul 2>nul
if errorlevel 1 (
  echo %M_ONLINE%
  "%PY%" -m pip install -r "%ROOT%\requirements.txt" || (pause ^& exit /b 1)
)

if not exist "%ROOT%\.env" (
  "%PY%" -c "import secrets;print('DJANGO_SECRET_KEY='+secrets.token_urlsafe(50))" > "%ROOT%\.env"
)

echo %M_DB%
"%PY%" "%ROOT%\manage.py" migrate --noinput || (pause & exit /b 1)
echo %M_STATIC%
"%PY%" "%ROOT%\manage.py" collectstatic --noinput >nul

"%PY%" "%ROOT%\manage.py" shell -c "import sys;from django.contrib.auth import get_user_model as g;sys.exit(0 if g().objects.exists() else 1)" >nul 2>nul
if errorlevel 1 (
  echo %M_OWNER%
  "%PY%" "%ROOT%\manage.py" createowner || (pause & exit /b 1)
) else (
  echo %M_OWNER_EXISTS%
)
echo.
echo %M_DONE%
pause
endlocal
