@echo off
cd /d "%~dp0"
where py >nul 2>&1
if errorlevel 1 (
 python -m venv .venv
) else (
 py -3 -m venv .venv
)
if errorlevel 1 exit /b 1
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip || exit /b 1
python -m pip install -r requirements.txt || exit /b 1
if not exist .env copy .env.example .env
python manage.py migrate || exit /b 1
python manage.py seed_medigo || exit /b 1
python manage.py check || exit /b 1
echo Create your platform administrator:
python manage.py createsuperuser
pause
