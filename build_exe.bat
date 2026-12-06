@echo off
rem Buduje ECU_Logger.exe (jeden plik). Uruchom w 32-bitowym Pythonie, jesli uzywasz sterownika J2534 32-bit (Tactrix).
cd /d "%~dp0"
python -m pip install -r requirements.txt pyinstaller
python -m PyInstaller --noconfirm ECU_Logger.spec
echo Gotowe: dist\ECU_Logger.exe
pause
