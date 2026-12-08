@echo off
REM SecureBank Assist - double-click to install on Windows
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" %*
pause
