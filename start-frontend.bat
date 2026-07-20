@echo off
chcp 65001 >nul 2>&1

echo.
echo Starting frontend dev server...
echo   URL      : http://localhost:5173
echo   Close this window to stop.
echo ============================================

cd /d "%~dp0frontend"
call npm run dev
pause
