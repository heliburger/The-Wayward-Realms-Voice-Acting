@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" goto missing
start "" ".venv\Scripts\pythonw.exe" -m wayward.app
exit /b

:missing
echo.
echo  Some parts are missing.
echo  Please use the download called Wayward-Voice-Reader.zip, from the link on the front page.
echo.
pause
