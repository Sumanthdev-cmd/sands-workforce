@echo off
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0INSTALL_SERVER.ps1"
if errorlevel 1 echo Installation stopped. Keep the error above.
pause
