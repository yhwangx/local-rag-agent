@echo off
chcp 65001 >nul 2>&1

cd /d "%~dp0backend"

echo ============================================
echo   Starting Local RAG Agent (Production Mode)
echo   http://localhost:8000
echo   Docs: http://localhost:8000/docs
echo   Close this window to stop
echo ============================================

call venv\Scripts\activate.bat

:: Build frontend if not built
if not exist "..\frontend\dist\index.html" (
    echo Building frontend...
    cd /d "%~dp0..\frontend"
    call npm run build
    cd /d "%~dp0backend"
)

python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
pause
