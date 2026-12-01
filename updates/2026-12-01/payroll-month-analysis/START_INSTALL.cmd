@echo off
if not exist "%~dp0INSTALL_SERVER.ps1" (
 echo Please extract the entire ZIP first, then run START_INSTALL.cmd.
 pause
 exit /b 1
)
powershell.exe -NoProfile -STA -ExecutionPolicy Bypass -File "%~dp0INSTALL_SERVER.ps1"
pause
