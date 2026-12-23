@echo off
rem Double click me to open the page next to the game. The coach does this by itself.
cd /d "%~dp0"
.venv\Scripts\python.exe coach.py display %* || pause
