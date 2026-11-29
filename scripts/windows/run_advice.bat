@echo off
rem Berater einmal ausführen; Dashboard liegt danach in data\dashboard.html (+ Telegram, falls konfiguriert)
cd /d "%~dp0..\.."
if not exist data mkdir data
if exist .venv\Scripts\activate.bat call .venv\Scripts\activate.bat
python advise.py --notify >> data\advice.log 2>&1
if exist data\dashboard.html start "" data\dashboard.html
