@echo off
REM AgentLens - One-command startup script for Windows
REM First run: installs everything. Subsequent runs: just starts the servers.
REM
REM Usage:
REM   start.bat            Start normally
REM   start.bat --debug    Start with debug logging and verbose output

setlocal enabledelayedexpansion

set "PROJECT_ROOT=%~dp0"
REM Remove trailing backslash for cleaner path joining
if "%PROJECT_ROOT:~-1%"=="\" set "PROJECT_ROOT=%PROJECT_ROOT:~0,-1%"
set "BACKEND_DIR=%PROJECT_ROOT%\webapp\backend"
set "FRONTEND_DIR=%PROJECT_ROOT%\webapp\frontend"
set "DEBUG_MODE=0"
if "%1"=="--debug" set "DEBUG_MODE=1"

echo.
echo Starting AgentLens
echo ================================================

REM --- Check prerequisites ---
where python >nul 2>&1
if %errorlevel% neq 0 (
    echo.
    echo ERROR: Python is not installed or not on PATH.
    echo.
    echo Install Python 3.11+ from https://www.python.org/downloads/
    echo IMPORTANT: Check "Add Python to PATH" during installation.
    echo.
    pause
    exit /b 1
)

where node >nul 2>&1
if %errorlevel% neq 0 (
    echo.
    echo ERROR: Node.js is not installed or not on PATH.
    echo.
    echo Install Node.js 18+ from https://nodejs.org/
    echo.
    pause
    exit /b 1
)

REM Verify Python version is 3.11+
for /f "tokens=2 delims= " %%v in ('python --version 2^>^&1') do set "PYVER=%%v"
echo Found Python %PYVER%

for /f "tokens=1 delims=." %%a in ("%PYVER%") do set "PYMAJOR=%%a"
for /f "tokens=2 delims=." %%a in ("%PYVER%") do set "PYMINOR=%%a"
if %PYMAJOR% lss 3 (
    echo ERROR: Python 3.11+ required, found %PYVER%
    pause
    exit /b 1
)
if %PYMAJOR% equ 3 if %PYMINOR% lss 11 (
    echo ERROR: Python 3.11+ required, found %PYVER%
    pause
    exit /b 1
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
echo [1/4] Setting up backend...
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

REM Check if requirements need installing
set "HASH_FILE=venv\.requirements_installed"
set "NEEDS_INSTALL=0"

if not exist "%HASH_FILE%" (
    set "NEEDS_INSTALL=1"
) else (
    REM Reinstall if requirements.txt is newer than our marker file
    for %%A in (requirements.txt) do set "REQ_TIME=%%~tA"
    for %%A in ("%HASH_FILE%") do set "HASH_TIME=%%~tA"
    if "!REQ_TIME!" neq "!HASH_TIME!" set "NEEDS_INSTALL=1"
)

if "!NEEDS_INSTALL!"=="1" (
    echo Installing backend dependencies ^(this may take a few minutes on first run^)...
    pip install -r requirements.txt -q
    if !errorlevel! neq 0 (
        echo ERROR: pip install failed. Check the output above for details.
        pause
        exit /b 1
    )
    echo installed > "%HASH_FILE%"
    echo Backend dependencies installed.
) else (
    echo Backend dependencies up to date.
)

REM ================================================================
REM Start Backend Server
REM ================================================================
echo.
echo [2/4] Starting backend server...

REM Write a small launcher script that the child cmd window will execute.
REM This avoids the nested-quote problem with "start ... cmd /c ..."
set "LAUNCHER=%BACKEND_DIR%\venv\.start_backend.bat"
(
    echo @echo off
    echo title AgentLens Backend
    echo cd /d "%BACKEND_DIR%"
    echo call venv\Scripts\activate.bat
    echo set "PYTHONPATH=%PROJECT_ROOT%;%%PYTHONPATH%%"
    if "!DEBUG_MODE!"=="1" (
        echo uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload --log-level debug
    ) else (
        echo uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
    )
) > "%LAUNCHER%"

start "AgentLens Backend" "%LAUNCHER%"

REM Wait for backend to be ready before starting frontend
echo Waiting for backend to be ready...
set "READY=0"
for /l %%i in (1,1,45) do (
    if "!READY!"=="0" (
        powershell -NoProfile -Command "try { Invoke-WebRequest -Uri 'http://localhost:8000/docs' -UseBasicParsing -TimeoutSec 1 -ErrorAction Stop | Out-Null; exit 0 } catch { exit 1 }" >nul 2>&1
        if !errorlevel! equ 0 (
            echo Backend is ready.
            set "READY=1"
        ) else (
            REM Show a dot for progress
            set /p "=." <nul
            timeout /t 1 /nobreak >nul
        )
    )
)
echo.
if "!READY!"=="0" (
    echo WARNING: Backend did not respond within 45 seconds.
    echo The backend window may show errors. Check it for details.
    echo Starting frontend anyway...
)

REM ================================================================
REM Frontend Setup
REM ================================================================
echo.
echo [3/4] Setting up frontend...
cd /d "%FRONTEND_DIR%"
if %errorlevel% neq 0 (
    echo ERROR: Frontend directory not found: %FRONTEND_DIR%
    pause
    exit /b 1
)

REM Install npm dependencies if needed
if not exist "node_modules\package.json" (
    if not exist "node_modules" (
        echo Installing frontend dependencies ^(this may take a minute^)...
    ) else (
        echo Reinstalling frontend dependencies...
    )
    call npm install
    if !errorlevel! neq 0 (
        echo ERROR: npm install failed. Check the output above for details.
        pause
        exit /b 1
    )
    echo Frontend dependencies installed.
) else (
    echo Frontend dependencies up to date.
)

REM ================================================================
REM Start Frontend Server
REM ================================================================
echo.
echo [4/4] Starting frontend server...

set "FE_LAUNCHER=%FRONTEND_DIR%\node_modules\.start_frontend.bat"
(
    echo @echo off
    echo title AgentLens Frontend
    echo cd /d "%FRONTEND_DIR%"
    echo npm run dev
) > "%FE_LAUNCHER%"

start "AgentLens Frontend" "%FE_LAUNCHER%"

REM Give Vite a moment to print its URL
timeout /t 3 /nobreak >nul

echo.
echo ================================================
echo.
echo   AgentLens is running!
echo.
echo   Frontend:  http://localhost:3000
echo   Backend:   http://localhost:8000
echo   API Docs:  http://localhost:8000/docs
echo.
echo   First time? Open a new terminal and run:
echo     cd webapp\backend
echo     venv\Scripts\activate
echo     playwright install chromium
echo.
echo   To stop: close the Backend and Frontend windows,
echo   or press Ctrl+C in each.
echo.
echo ================================================
echo.
echo This window can be closed safely.
pause
