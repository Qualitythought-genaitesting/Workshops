@echo off
REM SecureBank Assist launcher: start.bat (menu) or start.bat web^|chat^|groq^|test^|redteam^|weaken^|blueteam^|alerts^|release^|doctor^|setkey
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (echo Not installed yet. Double-click install.bat first. & pause & exit /b 1)
set "PATH=%~dp0.venv\Scripts;%PATH%"
".venv\Scripts\python.exe" launcher.py %*
