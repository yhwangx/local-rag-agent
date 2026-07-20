@echo off
chcp 65001 >nul 2>&1

cd /d "%~dp0backend"

echo ============================================
echo   Starting Backend API
echo   http://localhost:8000
echo   Docs: http://localhost:8000/docs
echo   Close this window to stop
echo ============================================

call venv\Scripts\activate.bat
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
pause
