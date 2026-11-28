@echo off
setlocal

cd /d "%~dp0"

echo ========================================
echo  CMS Database Schema Fix
echo ========================================
echo.

set "APP_PY=venv\Scripts\python.exe"

if exist "venv\pyvenv.cfg" (
    findstr /C:"C:\Program Files\Python313" "venv\pyvenv.cfg" >nul 2>&1
    if not errorlevel 1 (
        if not exist "C:\Program Files\Python313\python.exe" (
            echo Old copied virtual environment points to missing Python.
            echo Rebuilding venv for this PC...
            rmdir /s /q venv
        )
    )
)

if not exist "%APP_PY%" (
    echo Creating Python virtual environment...
    py -3 -m venv venv
    if errorlevel 1 (
        python -m venv venv
    )
    if not exist "%APP_PY%" (
        echo.
        echo ERROR: Python is not installed or not available in PATH.
        echo Install Python 3.11 or newer, tick "Add python.exe to PATH", then run again.
        echo.
        pause
        exit /b 1
    )
)

echo Installing/updating required packages...
"%APP_PY%" -m pip install --upgrade pip
"%APP_PY%" -m pip install -r requirements.txt
if errorlevel 1 (
    echo.
    echo ERROR: Package installation failed.
    echo Check internet connection, then run again.
    echo.
    pause
    exit /b 1
)

echo Applying missing database columns and tables...
"%APP_PY%" upgrade_calibration_schema.py

if errorlevel 1 (
    echo.
    echo ERROR: Schema update failed.
    echo Check PostgreSQL connection, database name, username, password, and ALTER permission.
    echo.
    pause
    exit /b 1
)

echo.
echo Database schema is updated successfully.
echo Now run run.bat to start CMS.
echo.
pause
