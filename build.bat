@echo off
setlocal
cd /d "%~dp0"
where python >nul 2>nul
if errorlevel 1 (
    echo Python no esta instalado o no esta en PATH.
    pause
    exit /b 1
)

echo [1/3] Generando icono...
python tools\make_icon.py
if errorlevel 1 goto :error

echo [2/3] Instalando o actualizando PyInstaller...
python -m pip install --upgrade pyinstaller
if errorlevel 1 goto :error

echo [3/3] Empaquetando AstroBlast.exe...
python -m PyInstaller --noconfirm --clean --onefile --windowed --name AstroBlast --icon "assets\astroblast.ico" --add-data "assets\astroblast.ico;assets" --version-file "version_info.txt" game.py
if errorlevel 1 goto :error

echo.
echo Listo: dist\AstroBlast.exe
pause
exit /b 0

:error
echo.
echo La compilacion fallo.
pause
exit /b 1
