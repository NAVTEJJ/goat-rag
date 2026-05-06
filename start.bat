@echo off
setlocal enabledelayedexpansion

set "ROOT=%~dp0"
set "ROOT=%ROOT:~0,-1%"

title GOAT-RAG Launcher
echo.
echo   ===================================================
echo    GOAT-RAG -- Autonomous Knowledge Intelligence
echo   ===================================================
echo.

:: ── Check Python ────────────────────────────────────────────────────────────
python --version >nul 2>&1
if errorlevel 1 (
    echo   [ERROR] Python not found.
    echo   Install Python 3.10+ from https://python.org
    echo   Check "Add Python to PATH" during install.
    echo.
    pause & exit /b 1
)
echo   [OK] Python found

:: ── Check Node ──────────────────────────────────────────────────────────────
node --version >nul 2>&1
if errorlevel 1 (
    echo   [ERROR] Node.js not found.
    echo   Install Node.js 18+ from https://nodejs.org
    echo.
    pause & exit /b 1
)
echo   [OK] Node.js found
echo.

:: ── Virtual Environment ─────────────────────────────────────────────────────
echo   [1/4] Setting up Python virtual environment...
cd /d "%ROOT%\backend"

if not exist "venv\Scripts\python.exe" (
    python -m venv venv
    if errorlevel 1 (
        echo   [ERROR] Could not create virtual environment.
        pause & exit /b 1
    )
    echo         Created.
) else (
    echo         Already exists, skipping.
)

:: ── Backend Packages ────────────────────────────────────────────────────────
echo   [2/4] Installing backend packages (first run takes a few mins)...
call venv\Scripts\activate.bat
pip install -q -r requirements.txt
if errorlevel 1 (
    echo   [ERROR] pip install failed. See errors above.
    pause & exit /b 1
)
echo         Done.

:: ── Start Backend ───────────────────────────────────────────────────────────
echo   [3/4] Launching backend on http://localhost:8000 ...
start "GOAT-RAG Backend :8000" cmd /k "cd /d %ROOT%\backend && call venv\Scripts\activate.bat && set PYTHONUTF8=1 && uvicorn main:app --host 0.0.0.0 --port 8000 --reload"

:: ── Frontend Packages ───────────────────────────────────────────────────────
echo   [4/4] Setting up and starting frontend...
cd /d "%ROOT%\frontend"

if not exist "node_modules\.package-lock.json" (
    echo         Running npm install...
    call npm install --legacy-peer-deps
    if errorlevel 1 (
        echo   [ERROR] npm install failed. See errors above.
        pause & exit /b 1
    )
)

start "GOAT-RAG Frontend :3000" cmd /k "cd /d %ROOT%\frontend && npm run dev"

:: ── Done ────────────────────────────────────────────────────────────────────
echo.
echo   ===================================================
echo    All done! Wait ~10 seconds then open:
echo.
echo     App      >>  http://localhost:3000
echo     API Docs >>  http://localhost:8000/docs
echo.
echo    Close the two windows to stop the servers.
echo   ===================================================
echo.
pause
