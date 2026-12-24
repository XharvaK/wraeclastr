@echo off
rem Double click me. I only look for Python and start setup.py.
title Wraeclastr
cd /d "%~dp0"
set code=1
where py >nul 2>nul && goto launcher
python -c "import sys" >nul 2>nul && goto python
echo.
echo   Wraeclastr needs Python, a free program. It is not on this PC yet.
echo.
echo   1. Press a key: the website of Python opens. Click the yellow Download button and run the file.
echo   2. Tick "Add python.exe to PATH" on its first page, then "Install Now".
echo   3. Double click setup.bat again.
echo.
pause
start "" https://www.python.org/downloads/
exit /b %code%
:launcher
py -3 setup.py %*
set code=%errorlevel%
goto end
:python
python setup.py %*
set code=%errorlevel%
:end
echo.
pause
exit /b %code%
