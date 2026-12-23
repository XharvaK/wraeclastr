@echo off
rem Double click me. I only look for Python and start setup.py.
cd /d "%~dp0"
where py >nul 2>nul && (py -3 setup.py %* & goto end)
python -c "import sys" >nul 2>nul && (python setup.py %* & goto end)
echo Wraeclastr needs Python 3.11 or newer. Get it from https://www.python.org/downloads/ and run me again.
:end
echo.
pause
