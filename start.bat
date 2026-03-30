@echo off
REM AgentLens - One-command startup script for Windows
REM First run: installs everything. Subsequent runs: just starts the servers.

setlocal enabledelayedexpansion

set "PROJECT_ROOT=%~dp0"
set "BACKEND_DIR=%PROJECT_ROOT%webapp\backend"
set "FRONTEND_DIR=%PROJECT_ROOT%webapp\frontend"

echo.
echo Starting AgentLens
echo ================================================

REM --- Kill any existing AgentLens processes ---
for /f "tokens=5" %%a in ('netstat -aon ^| findstr ":8000.*LISTENING" 2^>nul') do (
    echo Stopping existing backend on port 8000 (PID: %%a)...
    taskkill /PID %%a /F >nul 2>&1
)
for /f "tokens=5" %%a in ('netstat -aon ^| findstr ":3000.*LISTENING" 2^>nul') do (
    echo Stopping existing frontend on port 3000 (PID: %%a)...
    taskkill /PID %%a /F >nul 2>&1
)

REM --- Backend Setup ---
echo.
echo Backend (FastAPI)...
cd /d "%BACKEND_DIR%"

REM Create virtual environment if it doesn't exist
if not exist "venv" (
    echo Creating Python virtual environment...
    python -m venv venv
)

REM Activate virtual environment
call venv\Scripts\activate.bat
set "PYTHONPATH=%PROJECT_ROOT%;%PYTHONPATH%"

REM Check if requirements need installing
set "HASH_FILE=venv\.requirements_hash"
set "NEEDS_INSTALL=0"

if not exist "%HASH_FILE%" (
    set "NEEDS_INSTALL=1"
) else (
    REM Compare requirements.txt modification date with hash file
    for %%F in (requirements.txt) do set "REQ_DATE=%%~tF"
    for %%F in ("%HASH_FILE%") do set "HASH_DATE=%%~tF"
    if "!REQ_DATE!" neq "!HASH_DATE!" set "NEEDS_INSTALL=1"
)

if "!NEEDS_INSTALL!"=="1" (
    echo Installing backend dependencies...
    pip install -r requirements.txt -q
    copy /y nul "%HASH_FILE%" >nul 2>&1
    copy /b requirements.txt+nul "%HASH_FILE%" >nul 2>&1
    echo Installed > "%HASH_FILE%"
) else (
    echo Dependencies up to date.
)

REM Start backend server
if "%1"=="--debug" (
    echo Starting uvicorn server on port 8000 (debug mode)...
    start "AgentLens Backend" cmd /c "cd /d "%BACKEND_DIR%" && call venv\Scripts\activate.bat && set PYTHONPATH=%PROJECT_ROOT%;%%PYTHONPATH%% && uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload --log-level debug"
) else (
    echo Starting uvicorn server on port 8000...
    start "AgentLens Backend" cmd /c "cd /d "%BACKEND_DIR%" && call venv\Scripts\activate.bat && set PYTHONPATH=%PROJECT_ROOT%;%%PYTHONPATH%% && uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload"
)

REM Wait for backend to be ready
echo Waiting for backend to be ready...
set "READY=0"
for /l %%i in (1,1,30) do (
    if "!READY!"=="0" (
        powershell -Command "try { $r = Invoke-WebRequest -Uri 'http://localhost:8000/docs' -UseBasicParsing -TimeoutSec 1 -ErrorAction Stop; exit 0 } catch { exit 1 }" >nul 2>&1
        if !errorlevel! equ 0 (
            echo Backend is ready.
            set "READY=1"
        ) else (
            timeout /t 1 /nobreak >nul
        )
    )
)
if "!READY!"=="0" (
    echo WARNING: Backend did not respond in time, starting frontend anyway...
)

REM --- Frontend Setup ---
echo.
echo Frontend (React + Vite)...
cd /d "%FRONTEND_DIR%"

REM Install npm dependencies if needed
if not exist "node_modules" (
    echo Installing frontend dependencies...
    call npm install
) else (
    REM Check if package-lock.json is newer than node_modules
    set "NEEDS_NPM=0"
    for %%F in (package-lock.json) do set "LOCK_DATE=%%~tF"
    for %%F in (node_modules\.package-lock.json) do set "MOD_DATE=%%~tF"
    if "!LOCK_DATE!" neq "!MOD_DATE!" (
        echo Installing frontend dependencies...
        call npm install
    ) else (
        echo Dependencies up to date.
    )
)

echo Starting Vite dev server on port 3000...
start "AgentLens Frontend" cmd /c "cd /d "%FRONTEND_DIR%" && npm run dev"

echo.
echo ================================================
echo AgentLens is running!
echo.
echo    Frontend: http://localhost:3000
echo    Backend:  http://localhost:8000
echo    API Docs: http://localhost:8000/docs
echo.
echo First time? Run this once for Q4 Platform token fetching:
echo    cd webapp\backend ^&^& venv\Scripts\activate ^&^& playwright install chromium
echo.
echo Close this window or press Ctrl+C to stop.
echo ================================================

REM Keep the window open
pause
