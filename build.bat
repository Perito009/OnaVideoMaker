@echo off
REM Build OnaVideoMaker.exe using PyInstaller
REM Run this from the OnaVideoMaker directory

echo.
echo ======================================================
echo Building OnaVideoMaker v1.0.5 Executable
echo ======================================================
echo.

REM Check if PyInstaller is installed
.buildvenv\Scripts\pyinstaller.exe --version >nul 2>&1
if errorlevel 1 (
    echo Installing PyInstaller...
    .buildvenv\Scripts\pip.exe install pyinstaller
)

REM Build the application
echo Building desktop_app.py...
.buildvenv\Scripts\pyinstaller.exe ^
    --name "OnaVideoMaker" ^
    --onefile ^
    --windowed ^
    --icon assets/icon.ico ^
    --add-data "assets:assets" ^
    --add-data "docs:docs" ^
    --add-data "bin:bin" ^
    --hidden-import=faster_whisper ^
    --hidden-import=av ^
    --hidden-import=openai ^
    --hidden-import=requests ^
    --hidden-import=PySide6 ^
    --collect-all PySide6 ^
    --collect-all faster_whisper ^
    --collect-all av ^
    desktop_app.py

echo.
echo ======================================================
echo Build Complete!
echo ======================================================
echo.
echo Output: dist\OnaVideoMaker.exe
echo.
echo Next: Test the executable in dist\OnaVideoMaker.exe
echo.

pause
