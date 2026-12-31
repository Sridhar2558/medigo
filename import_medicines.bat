@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\activate.bat" call ".venv\Scripts\activate.bat"
if not exist "data\updated_indian_medicine_data.csv" (
    echo Medicine CSV missing. Place it in the data folder.
    exit /b 1
)
echo Stop the running Django server and back up your database before continuing.
pause
python manage.py migrate
if errorlevel 1 exit /b 1
python manage.py import_medicine_catalog
if errorlevel 1 exit /b 1
echo Central catalog import complete. Start Medigo and open Medicines.
pause
