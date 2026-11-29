@echo off
rem Baut dist\KryptoAssistent.exe (einmal ausführen, Python muss installiert sein)
cd /d "%~dp0..\.."
python -m pip install -r requirements.txt pyinstaller || goto :err
python -m PyInstaller --noconfirm --onefile --name KryptoAssistent --add-data ".env.example;." --collect-submodules pandas app.py || goto :err
echo.
echo Fertig: dist\KryptoAssistent.exe  (Doppelklick startet das Programm)
pause
exit /b 0
:err
echo Build fehlgeschlagen.
pause
exit /b 1
