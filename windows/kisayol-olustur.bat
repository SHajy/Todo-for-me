@echo off
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0kisayol-olustur.ps1"
timeout /t 3 >nul
