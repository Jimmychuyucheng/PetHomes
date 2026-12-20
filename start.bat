@echo off
REM One-command start (Windows): installs dependencies, builds the frontend,
REM then serves everything on http://127.0.0.1:8000
cd /d "%~dp0"
python -m venv .venv || goto :error
call .venv\Scripts\activate.bat
pip install -r backend\requirements.txt || goto :error
cd frontend
call npm install || goto :error
call npm run build || goto :error
cd ..\backend
python -m app
goto :eof
:error
echo Start failed. Check that Python 3.10+ and Node.js 18+ are installed.
pause
