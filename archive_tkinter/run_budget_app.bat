@echo off
REM HISTORICAL - NOT SUPPORTED. Kept for reference only.
REM Releases are built by tools\build_windows_exe.ps1 via .github\workflows\release.yml.
setlocal
set "VENV=%~dp0..\.venv"
if not exist "%VENV%\Scripts\pythonw.exe" set "VENV=%~dp0Budget project\.venv"
if not exist "%VENV%\Scripts\pythonw.exe" set "VENV=%~dp0.venv"
if not exist "%VENV%\Scripts\pythonw.exe" (
    echo Virtual environment not found.
    pause
    exit /b 1
)
cd /d "%~dp0Budget project"
start "" "%VENV%\Scripts\pythonw.exe" "%~dp0Budget project\budget_app.py"
