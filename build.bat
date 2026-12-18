@echo off
rem Builds a single Stretch.exe into .\dist
cd /d "%~dp0"
call npm --prefix web ci || exit /b 1
call npm --prefix web run build || exit /b 1
python -m pip install -r requirements.txt pyinstaller || exit /b 1
python -m PyInstaller --noconfirm --onefile --windowed --name Stretch ^
    --add-data "assets;assets" --add-data "web\dist;web\dist" --icon "assets\icon.ico" ^
    --exclude-module PySide6.Qt3DCore ^
    main.py || exit /b 1
echo.
echo Done: dist\Stretch.exe
