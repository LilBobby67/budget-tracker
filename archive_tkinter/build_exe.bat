@echo off
REM HISTORICAL - NOT SUPPORTED. Kept for reference only.
REM Releases are built by tools\build_windows_exe.ps1 via .github\workflows\release.yml.
setlocal
set "VENV=%~dp0..\.venv"
if not exist "%VENV%\Scripts\python.exe" set "VENV=%~dp0Budget project\.venv"
if not exist "%VENV%\Scripts\python.exe" set "VENV=%~dp0.venv"
if not exist "%VENV%\Scripts\python.exe" (
    echo Virtual environment not found.
    pause
    exit /b 1
)
cd /d "%~dp0Budget project"
echo Building standalone Windows EXE with PyInstaller...
"%VENV%\Scripts\python.exe" -m PyInstaller ^
    --noconfirm ^
    --clean ^
    --onefile ^
    --windowed ^
    --name "BudgetTracker" ^
    --icon "%CD%\assets\app_icon.ico" ^
    --add-data "%CD%\assets;assets" ^
    --distpath "dist" ^
    --workpath "build\pyinstaller_work" ^
    --specpath "build\pyinstaller_work" ^
    --collect-data customtkinter ^
    --hidden-import matplotlib.backends.backend_tkagg ^
    --hidden-import PIL._tkinter_finder ^
    --exclude-module flet ^
    --exclude-module flet_desktop ^
    --exclude-module flet_cli ^
    --exclude-module scipy ^
    --exclude-module pandas ^
    --exclude-module IPython ^
    --exclude-module pytest ^
    --exclude-module PyQt5 ^
    --exclude-module PyQt6 ^
    --exclude-module PySide6 ^
    budget_app.py

if %ERRORLEVEL% NEQ 0 (
    echo.
    echo EXE build failed with exit code %ERRORLEVEL%.
    pause
    exit /b %ERRORLEVEL%
)
echo.
echo Build complete! Standalone EXE location:
echo %~dp0Budget project\dist\BudgetTracker.exe
pause
