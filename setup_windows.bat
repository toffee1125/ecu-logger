@echo off
cd /d "%~dp0"
echo Instaluje biblioteki (udsoncan, pyserial)...
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
echo.
echo Gotowe. Uruchom start.bat
echo UWAGA: sterowniki J2534 (np. Tactrix) sa zwykle 32-bitowe - do nich potrzebny jest 32-bitowy Python.
pause
