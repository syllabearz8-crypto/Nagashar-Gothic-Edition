@echo off
cd /d "%~dp0"
set "PY=py -3"
where py >nul 2>nul
if errorlevel 1 set "PY=python"
%PY% -m pip install --upgrade pyinstaller
if errorlevel 1 goto fail
%PY% -m PyInstaller --noconfirm --clean --onefile --windowed --name Nagashar_Gothic --icon nagashar.ico --add-data "nagashar.ico;." --add-data "citadel.png;." --add-data "arcane.png;." run.py
if errorlevel 1 goto fail
echo Done: dist\Nagashar_Gothic.exe
pause
exit /b 0
:fail
echo Build failed. Check Python installation and internet connection.
pause
exit /b 1
