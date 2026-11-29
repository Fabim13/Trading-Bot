@echo off
rem Wächter einmal ausführen (für die Windows-Aufgabenplanung)
cd /d "%~dp0..\.."
if not exist data mkdir data
if exist .venv\Scripts\activate.bat call .venv\Scripts\activate.bat
echo ==== %date% %time% ==== >> data\guardian.log
python main.py --once --yes >> data\guardian.log 2>&1
