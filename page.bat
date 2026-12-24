@echo off
rem Double click me to open the page next to the game. The coach does this by itself.
cd /d "%~dp0"
if exist .venv\Scripts\python.exe goto page
echo.
echo   Setup comes first. It takes about five minutes. I start it now.
echo.
call "%~dp0setup.bat"
exit /b
:page
.venv\Scripts\python.exe coach.py display %* || pause
