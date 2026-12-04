@echo off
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
