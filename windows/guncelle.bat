@echo off
setlocal
call "%~dp0_ortam.bat"
if not exist "%PY%" (
  echo %M_NOSETUP%
  pause
  exit /b 1
)
echo %M_UPDATING%
call "%~dp0durdur.bat" >nul
where git >nul 2>nul && (git -C "%ROOT%" pull --ff-only) || echo %M_NOGIT%
"%PY%" -m pip install --no-index --find-links "%ROOT%\windows\wheels" -r "%ROOT%\requirements.txt" >nul 2>nul
if errorlevel 1 (
  echo %M_ONLINE%
  "%PY%" -m pip install -r "%ROOT%\requirements.txt" || (pause ^& exit /b 1)
)
"%PY%" "%ROOT%\manage.py" migrate --noinput || (pause & exit /b 1)
"%PY%" "%ROOT%\manage.py" collectstatic --noinput >nul
echo %M_UPDATED%
call "%~dp0baslat.bat"
endlocal
