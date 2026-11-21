@echo off
cd /d "%~dp0"
echo Starting SmartServicesBot locally...
call .venv\Scripts\activate.bat
python bot.py
pause
