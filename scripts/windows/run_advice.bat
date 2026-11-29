@echo off
rem Berater einmal ausführen; Bericht liegt danach in data\last_advice.txt (+ Telegram, falls konfiguriert)
cd /d "%~dp0..\.."
if not exist data mkdir data
if exist .venv\Scripts\activate.bat call .venv\Scripts\activate.bat
python advise.py --notify >> data\advice.log 2>&1
if exist data\last_advice.txt start notepad data\last_advice.txt
