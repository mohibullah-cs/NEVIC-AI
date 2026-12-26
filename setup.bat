@echo off
cd /d "%~dp0"
set "PY=python"
where py >nul 2>nul && set "PY=py -3"
%PY% -c "import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)" || (echo Python 3.10 or newer is required. Get it from python.org & pause & exit /b 1)
if not exist .venv %PY% -m venv .venv || (echo Could not create the virtual environment. & pause & exit /b 1)
.venv\Scripts\python.exe -m pip install -r requirements.txt || (echo Install failed. & pause & exit /b 1)
if not exist .env copy .env.example .env >nul
echo.
echo Setup complete. Add your GROQ_API_KEY to .env, save it, then run run.bat
start "" notepad .env
pause
