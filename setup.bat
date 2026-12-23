@echo off
rem Double click me. I only look for Python and start setup.py.
cd /d "%~dp0"
set code=1
where py >nul 2>nul && goto launcher
python -c "import sys" >nul 2>nul && goto python
echo Wraeclastr needs Python 3.11 or newer. Get it from https://www.python.org/downloads/ and run me again.
goto end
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
