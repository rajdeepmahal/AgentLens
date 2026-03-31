@echo off
REM AgentLens - One-command startup script for Windows
REM First run: installs everything. Subsequent runs: just starts the servers.
REM
REM Usage:  start.bat           Start normally
REM         start.bat --debug   Start with debug logging

setlocal enabledelayedexpansion

set "PROJECT_ROOT=%~dp0"
if "%PROJECT_ROOT:~-1%"=="\" set "PROJECT_ROOT=%PROJECT_ROOT:~0,-1%"
set "BACKEND_DIR=%PROJECT_ROOT%\webapp\backend"
set "FRONTEND_DIR=%PROJECT_ROOT%\webapp\frontend"

echo.
echo Starting AgentLens
echo ================================================

REM --- Check prerequisites ---
where python >nul 2>&1
if %errorlevel% neq 0 (
    echo ERROR: Python is not installed or not on PATH.
    echo Install Python 3.11+ from https://www.python.org/downloads/
    echo IMPORTANT: Check "Add Python to PATH" during installation.
    pause
    exit /b 1
)

where node >nul 2>&1
if %errorlevel% neq 0 (
    echo ERROR: Node.js is not installed or not on PATH.
    echo Install Node.js 18+ from https://nodejs.org/
    pause
    exit /b 1
)

REM --- Root dependencies (uv sync) ---
where uv >nul 2>&1
if %errorlevel% neq 0 (
    echo 'uv' not found -- installing automatically...
    powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
    REM Refresh PATH so uv is available in this session
    set "PATH=%USERPROFILE%\.local\bin;%USERPROFILE%\.cargo\bin;%PATH%"
)
where uv >nul 2>&1
if %errorlevel% equ 0 (
    echo Installing root dependencies ^(uv sync^)...
    cd /d "%PROJECT_ROOT%"
    uv sync
) else (
    echo WARNING: uv installation failed -- skipping root dependency sync.
    echo    Install manually: powershell -c "irm https://astral.sh/uv/install.ps1 | iex"
)

REM --- Kill any existing AgentLens processes ---
for /f "tokens=5" %%a in ('netstat -aon 2^>nul ^| findstr ":8000.*LISTENING"') do (
    echo Stopping existing process on port 8000 ^(PID: %%a^)...
    taskkill /PID %%a /F >nul 2>&1
)
for /f "tokens=5" %%a in ('netstat -aon 2^>nul ^| findstr ":3000.*LISTENING"') do (
    echo Stopping existing process on port 3000 ^(PID: %%a^)...
    taskkill /PID %%a /F >nul 2>&1
)

REM ================================================================
REM Backend Setup
REM ================================================================
echo.
echo Backend ^(FastAPI^)...
cd /d "%BACKEND_DIR%"
if %errorlevel% neq 0 (
    echo ERROR: Backend directory not found: %BACKEND_DIR%
    pause
    exit /b 1
)

REM Create virtual environment if it doesn't exist
if not exist "venv\Scripts\activate.bat" (
    echo Creating Python virtual environment...
    python -m venv venv
    if %errorlevel% neq 0 (
        echo ERROR: Failed to create virtual environment.
        pause
        exit /b 1
    )
)

REM Activate virtual environment
call venv\Scripts\activate.bat

REM Only install if requirements changed or never installed
set "HASH_FILE=venv\.requirements_hash"
set "NEEDS_INSTALL=0"
if not exist "%HASH_FILE%" (
    set "NEEDS_INSTALL=1"
) else (
    REM Use certutil to compute MD5 hash of requirements.txt
    for /f "skip=1 tokens=*" %%h in ('certutil -hashfile requirements.txt MD5 2^>nul ^| findstr /v "hash"') do (
        set "REQ_HASH=%%h"
    )
    set /p "SAVED_HASH=" < "%HASH_FILE%"
    if "!REQ_HASH!" neq "!SAVED_HASH!" set "NEEDS_INSTALL=1"
)

if "!NEEDS_INSTALL!"=="1" (
    echo Installing backend dependencies...
    pip install -r requirements.txt -q
    if !errorlevel! neq 0 (
        echo ERROR: pip install failed.
        pause
        exit /b 1
    )
    REM Install Playwright Chromium for token fetching
    echo Installing Playwright Chromium browser...
    playwright install chromium >nul 2>&1
    REM Save hash
    for /f "skip=1 tokens=*" %%h in ('certutil -hashfile requirements.txt MD5 2^>nul ^| findstr /v "hash"') do (
        echo %%h> "%HASH_FILE%"
    )
) else (
    echo Dependencies up to date.
)

REM Ensure Playwright Chromium is installed (even if deps were cached)
where playwright >nul 2>&1
if %errorlevel% equ 0 (
    playwright install chromium >nul 2>&1
)

REM Start backend server via launcher script (avoids nested-quote issues)
set "BACKEND_LAUNCHER=%BACKEND_DIR%\venv\.start_backend.bat"
(
    echo @echo off
    echo title AgentLens Backend
    echo cd /d "%BACKEND_DIR%"
    echo call venv\Scripts\activate.bat
    echo set "PYTHONPATH=%PROJECT_ROOT%;%%PYTHONPATH%%"
    if "%1"=="--debug" (
        echo echo Starting uvicorn server on port 8000 ^(debug mode^)...
        echo uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload --log-level debug
    ) else (
        echo echo Starting uvicorn server on port 8000...
        echo uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
    )
) > "%BACKEND_LAUNCHER%"

start "AgentLens Backend" "%BACKEND_LAUNCHER%"

REM Wait for backend to be ready
echo Waiting for backend to be ready...
set "READY=0"
for /l %%i in (1,1,30) do (
    if "!READY!"=="0" (
        powershell -NoProfile -Command "try { Invoke-WebRequest -Uri 'http://localhost:8000/docs' -UseBasicParsing -TimeoutSec 1 -ErrorAction Stop | Out-Null; exit 0 } catch { exit 1 }" >nul 2>&1
        if !errorlevel! equ 0 (
            echo Backend is ready.
            set "READY=1"
        ) else (
            set /p "=." <nul
            timeout /t 1 /nobreak >nul
        )
    )
)
echo.
if "!READY!"=="0" (
    echo WARNING: Backend did not respond in time, starting frontend anyway...
)

REM ================================================================
REM Frontend Setup
REM ================================================================
echo.
echo Frontend ^(React + Vite^)...
cd /d "%FRONTEND_DIR%"
if %errorlevel% neq 0 (
    echo ERROR: Frontend directory not found: %FRONTEND_DIR%
    pause
    exit /b 1
)

REM Only npm install if node_modules missing or package-lock changed
set "LOCK_HASH_FILE=node_modules\.lock_hash"
set "NEEDS_NPM=0"
if not exist "node_modules" (
    set "NEEDS_NPM=1"
) else if not exist "%LOCK_HASH_FILE%" (
    set "NEEDS_NPM=1"
) else (
    for /f "skip=1 tokens=*" %%h in ('certutil -hashfile package-lock.json MD5 2^>nul ^| findstr /v "hash"') do (
        set "LOCK_HASH=%%h"
    )
    set /p "SAVED_LOCK_HASH=" < "%LOCK_HASH_FILE%"
    if "!LOCK_HASH!" neq "!SAVED_LOCK_HASH!" set "NEEDS_NPM=1"
)

if "!NEEDS_NPM!"=="1" (
    echo Installing frontend dependencies...
    call npm install
    if !errorlevel! neq 0 (
        echo ERROR: npm install failed.
        pause
        exit /b 1
    )
    for /f "skip=1 tokens=*" %%h in ('certutil -hashfile package-lock.json MD5 2^>nul ^| findstr /v "hash"') do (
        echo %%h> "%LOCK_HASH_FILE%"
    )
) else (
    echo Dependencies up to date.
)

REM Start frontend via launcher script
set "FE_LAUNCHER=%FRONTEND_DIR%\node_modules\.start_frontend.bat"
(
    echo @echo off
    echo title AgentLens Frontend
    echo cd /d "%FRONTEND_DIR%"
    echo npm run dev
) > "%FE_LAUNCHER%"

echo Starting Vite dev server on port 3000...
start "AgentLens Frontend" "%FE_LAUNCHER%"

echo.
echo ================================================
echo AgentLens is running!
echo.
echo    Frontend: http://localhost:3000
echo    Backend:  http://localhost:8000
echo    API Docs: http://localhost:8000/docs
echo.
echo First time? Open a new terminal and run:
echo    cd webapp\backend
echo    venv\Scripts\activate
echo    playwright install chromium
echo.
echo Press Ctrl+C to stop, or close the Backend/Frontend windows.
echo ================================================

pause
