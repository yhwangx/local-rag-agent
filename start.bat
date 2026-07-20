@echo off
chcp 65001 >nul 2>&1
setlocal EnableDelayedExpansion

cd /d "%~dp0"

echo ============================================
echo   Local RAG Agent - Start All
echo ============================================
echo.

echo [1/4] Checking Ollama...
curl -s http://localhost:11434/api/tags >nul 2>&1
if %errorlevel% neq 0 (
    echo   [WARN] Ollama is not running! Start Ollama first.
    pause
    exit /b 1
)
echo   [OK] Ollama is running

echo.
echo [2/4] Checking backend venv...
if not exist "backend\venv\Scripts\python.exe" (
    echo   Creating venv...
    cd backend
    python -m venv venv
    call venv\Scripts\activate.bat
    pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple --default-timeout=120
    cd ..
    echo   [OK] venv ready
) else (
    echo   [OK] venv found
)

echo.
echo [3/4] Checking frontend deps...
if not exist "frontend\node_modules" (
    echo   Installing npm deps...
    cd frontend
    call npm install
    cd ..
    echo   [OK] npm deps ready
) else (
    echo   [OK] node_modules found
)

echo.
echo [4/4] Launching services...
echo ============================================
echo   Backend  : http://localhost:8000
echo   API Docs : http://localhost:8000/docs
echo   Frontend : http://localhost:5173
echo ============================================

start "Backend" cmd /k "cd /d "%~dp0backend" && venv\Scripts\activate.bat && python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload"
start "Frontend" cmd /k "cd /d "%~dp0frontend" && npm run dev"

echo.
echo All services launched! Open http://localhost:5173
echo.
pause
