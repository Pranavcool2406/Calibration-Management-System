@echo off
setlocal
cd /d "%~dp0"
echo ==========================================
echo CMS DATABASE RESET - ZERO DATA
echo ==========================================
echo This will delete ALL entries and rebuild a fresh database.
echo Only default SuperAdmin login will be created.
echo.
set /p CONFIRM=Type RESET to continue: 
if /I not "%CONFIRM%"=="RESET" (
  echo Cancelled.
  pause
  exit /b 1
)
call "venv\Scripts\activate.bat"
python reset_database_zero.py
echo.
pause
