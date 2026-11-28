@echo off
setlocal

cd /d "%~dp0"

echo ========================================
echo  Calibration Management System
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

echo Checking port 5000...
for /f "tokens=5" %%P in ('netstat -ano ^| findstr ":5000" ^| findstr "LISTENING"') do (
    echo Port 5000 is already in use by PID %%P. Closing it...
    taskkill /PID %%P /F >nul 2>&1
)

echo.
echo Updating database schema if needed...
"%APP_PY%" upgrade_calibration_schema.py
if errorlevel 1 (
    echo.
    echo ERROR: Database schema update failed.
    echo Check PostgreSQL connection details and database permission, then run again.
    echo.
    pause
    exit /b 1
)

echo.
echo Starting CMS on:
echo http://127.0.0.1:5000
echo.
echo Keep this window open while using the app.
echo Close this window or press CTRL+C to stop the app and release the port.
echo.

"%APP_PY%" app.py

echo.
echo CMS stopped.
pause
