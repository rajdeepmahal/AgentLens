@echo off
REM Simple test runner script for Q-Agent Test Framework (Windows)
REM Usage: run.bat [command]

REM Check for help flags first (before activating venv)
if "%1"=="-help" goto :show_help
if "%1"=="--help" goto :show_help
if "%1"=="help" goto :show_help
if "%1"=="" goto :show_help

REM Activate virtual environment for actual test commands
call venv\Scripts\activate.bat

REM Parse command
if "%1"=="critical-dev-parallel" (
    echo Running critical tests in dev environment in parallel...
    pytest -v -s --dev -m critical -n 4
    goto :end
)
if "%1"=="critical-stage-parallel" (
    echo Running critical tests in stage environment in parallel...
    pytest -v -s --stage -m critical -n 4
    goto :end
)
if "%1"=="critical-prod-parallel" (
    echo Running critical tests in production environment in parallel...
    pytest -v -s --prod -m critical -n 4
    goto :end
)
if "%1"=="full-dev-parallel" (
    echo Running full suite in dev environment in parallel...
    pytest -v -s --dev -m full -n 4
    goto :end
)
if "%1"=="full-stage-parallel" (
    echo Running full suite in stage environment in parallel...
    pytest -v -s --stage -m full -n 4
    goto :end
)
if "%1"=="full-prod-parallel" (
    echo Running full suite in production environment in parallel...
    pytest -v -s --prod -m full -n 4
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

REM Unknown command
echo Unknown command: %1
echo Run 'run.bat --help' for available commands
exit /b 1
goto :end

:show_help
echo Q-Agent Test Framework - Simple Test Runner
echo.
echo Usage: run.bat [command]
echo.
echo Commands:
echo   critical-dev-parallel     - Run critical tests in dev environment in parallel
echo   critical-stage-parallel   - Run critical tests in stage environment in parallel
echo   critical-prod-parallel    - Run critical tests in production environment in parallel
echo   full-dev-parallel         - Run full test suite in dev environment in parallel
echo   full-stage-parallel       - Run full test suite in stage environment in parallel
echo   full-prod-parallel        - Run full test suite in production environment in parallel
echo   ui-dev                    - Run UI tests in dev environment
echo   ui-stage                  - Run UI tests in stage environment
echo   ui-prod                   - Run UI tests in production environment
echo.
echo Examples:
echo   run.bat critical-dev-parallel
echo   run.bat critical-stage-parallel
echo   run.bat full-dev-parallel
echo   run.bat ui-dev
exit /b 0
goto :end

:end

