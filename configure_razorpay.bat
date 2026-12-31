@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Please run setup_windows.bat first.
    pause
    exit /b 1
)
.venv\Scripts\python.exe manage.py configure_razorpay
if errorlevel 1 exit /b 1
echo.
echo Restart the Medigo server after configuring the keys.
pause
