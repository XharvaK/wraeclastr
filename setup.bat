@echo off
chcp 65001 >nul
rem Double click me. I only look for Python and start setup.py.
title Wraeclastr
cd /d "%~dp0"
set code=1
where py >nul 2>nul && goto launcher
python -c "import sys" >nul 2>nul && goto python
echo.
echo   Wraeclastr needs Python, a free program. It is not on this PC yet.
echo   Wraeclastr ücretsiz bir program olan Python'a ihtiyaç duyar. Bu bilgisayarda henüz kurulu değil.
echo.
echo   1. Press a key: the website of Python opens. Click the yellow Download button and run the file.
echo      Bir tuşa bas: Python'un sitesi açılacak. Sarı Download düğmesine tıkla ve dosyayı çalıştır.
echo   2. Tick "Add python.exe to PATH" on its first page, then "Install Now".
echo      İlk ekranda "Add python.exe to PATH" kutusunu işaretle, sonra "Install Now"a tıkla.
echo   3. Double click setup.bat again.
echo      setup.bat dosyasına tekrar çift tıkla.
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
