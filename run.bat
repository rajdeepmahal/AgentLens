@echo off
REM Simple test runner script for Q-Agent Test Framework (Windows)
REM Usage: run.bat [command]

REM Activate virtual environment
call venv\Scripts\activate.bat

REM Parse command
if "%1"=="critical-dev" (
    echo Running critical tests in dev environment...
    pytest -v -s --dev -m critical
    goto :end
)
if "%1"=="critical-stage" (
    echo Running critical tests in stage environment...
    pytest -v -s --stage -m critical
    goto :end
)
if "%1"=="critical-prod" (
    echo Running critical tests in production environment...
    pytest -v -s --prod -m critical
    goto :end
)
if "%1"=="full-dev" (
    echo Running full suite in dev environment...
    pytest -v -s --dev -m full
    goto :end
)
if "%1"=="full-stage" (
    echo Running full suite in stage environment...
    pytest -v -s --stage -m full
    goto :end
)
if "%1"=="full-prod" (
    echo Running full suite in production environment...
    pytest -v -s --prod -m full
    goto :end
)
if "%1"=="ui-dev" (
    echo Running UI tests in dev environment...
    pytest -v -s --dev -m ui
    goto :end
)
if "%1"=="ui-stage" (
    echo Running UI tests in stage environment...
    pytest -v -s --stage -m ui
    goto :end
)
if "%1"=="ui-prod" (
    echo Running UI tests in production environment...
    pytest -v -s --prod -m ui
    goto :end
)

REM Default: show help
echo Q-Agent Test Framework - Simple Test Runner
echo.
echo Usage: run.bat [command]
echo.
echo Commands:
echo   critical-dev     - Run critical tests in dev
echo   critical-stage   - Run critical tests in stage
echo   critical-prod    - Run critical tests in prod
echo   full-dev         - Run full suite in dev
echo   full-stage      - Run full suite in stage
echo   full-prod        - Run full suite in prod
echo   ui-dev           - Run UI tests in dev
echo   ui-stage         - Run UI tests in stage
echo   ui-prod          - Run UI tests in prod
echo.
echo Examples:
echo   run.bat critical-dev
echo   run.bat full-stage
goto :end

:end

