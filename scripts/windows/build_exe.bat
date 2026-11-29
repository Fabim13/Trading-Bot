@echo off
rem Baut dist\KryptoAssistent.exe selbst (Python 3.12 muss installiert sein). Normalerweise nicht nötig: fertige Version über GitHub Actions / Releases.
cd /d "%~dp0..\.."
python -m pip install -r requirements.txt pyinstaller || goto :err
python -m PyInstaller --noconfirm --onefile --windowed --name KryptoAssistent --icon assets\icon.ico --add-data "assets\icon.ico;assets" run_gui.py || goto :err
echo.
echo Fertig: dist\KryptoAssistent.exe  (Doppelklick startet das Programm)
pause
exit /b 0
:err
echo Build fehlgeschlagen.
pause
exit /b 1
