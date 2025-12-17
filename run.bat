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
if "%1"=="crit-dev-sidecar-v1" (
    echo Running critical tests in dev environment in parallel (sidecar-v1, streaming)...
    pytest -v -s --dev --q-version=sidecar-v1 --stream=true -m critical -n 5
    goto :end
)
if "%1"=="crit-stage-sidecar-v1" (
    echo Running critical tests in stage environment in parallel (sidecar-v1, streaming)...
    pytest -v -s --stage --q-version=sidecar-v1 --stream=true -m critical -n 5
    goto :end
)
if "%1"=="crit-prod-sidecar-v1" (
    echo Running critical tests in production environment in parallel (sidecar-v1, streaming)...
    pytest -v -s --prod --q-version=sidecar-v1 --stream=true -m critical -n 5
    goto :end
)
if "%1"=="suite-dev-sidecar-v1" (
    echo Running full suite in dev environment in parallel (sidecar-v1, streaming)...
    pytest -v -s --dev --q-version=sidecar-v1 --stream=true -m full -n 5
    goto :end
)
if "%1"=="suite-stage-sidecar-v1" (
    echo Running full suite in stage environment in parallel (sidecar-v1, streaming)...
    pytest -v -s --stage --q-version=sidecar-v1 --stream=true -m full -n 5
    goto :end
)
if "%1"=="suite-prod-sidecar-v1" (
    echo Running full suite in production environment in parallel (sidecar-v1, streaming)...
    pytest -v -s --prod --q-version=sidecar-v1 --stream=true -m full -n 5
    goto :end
)
if "%1"=="crit-dev-legacy" (
    echo Running critical tests in dev environment in parallel (legacy backend, no streaming)...
    pytest -v -s --dev --q-version=legacy --stream=false -m critical -n 5
    goto :end
)
if "%1"=="crit-stage-legacy" (
    echo Running critical tests in stage environment in parallel (legacy backend, no streaming)...
    pytest -v -s --stage --q-version=legacy --stream=false -m critical -n 5
    goto :end
)
if "%1"=="crit-prod-legacy" (
    echo Running critical tests in production environment in parallel (legacy backend, no streaming)...
    pytest -v -s --prod --q-version=legacy --stream=false -m critical -n 5
    goto :end
)
if "%1"=="suite-dev-legacy" (
    echo Running full suite in dev environment in parallel (legacy backend, no streaming)...
    pytest -v -s --dev --q-version=legacy --stream=false -m full -n 5
    goto :end
)
if "%1"=="suite-stage-legacy" (
    echo Running full suite in stage environment in parallel (legacy backend, no streaming)...
    pytest -v -s --stage --q-version=legacy --stream=false -m full -n 5
    goto :end
)
if "%1"=="suite-prod-legacy" (
    echo Running full suite in production environment in parallel (legacy backend, no streaming)...
    pytest -v -s --prod --q-version=legacy --stream=false -m full -n 5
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
echo   crit-dev-sidecar-v1       - Run critical tests in dev (parallel, sidecar-v1, streaming)
echo   crit-stage-sidecar-v1     - Run critical tests in stage (parallel, sidecar-v1, streaming)
echo   crit-prod-sidecar-v1      - Run critical tests in prod (parallel, sidecar-v1, streaming)
echo   suite-dev-sidecar-v1      - Run full suite in dev (parallel, sidecar-v1, streaming)
echo   suite-stage-sidecar-v1    - Run full suite in stage (parallel, sidecar-v1, streaming)
echo   suite-prod-sidecar-v1     - Run full suite in prod (parallel, sidecar-v1, streaming)
echo   crit-dev-legacy           - Run critical tests in dev (parallel, legacy backend, no streaming)
echo   crit-stage-legacy         - Run critical tests in stage (parallel, legacy backend, no streaming)
echo   crit-prod-legacy          - Run critical tests in prod (parallel, legacy backend, no streaming)
echo   suite-dev-legacy          - Run full suite in dev (parallel, legacy backend, no streaming)
echo   suite-stage-legacy        - Run full suite in stage (parallel, legacy backend, no streaming)
echo   suite-prod-legacy         - Run full suite in prod (parallel, legacy backend, no streaming)
echo   ui-dev                    - Run UI tests in dev environment
echo   ui-stage                  - Run UI tests in stage environment
echo   ui-prod                   - Run UI tests in production environment
echo.
echo Examples:
echo   run.bat crit-dev-sidecar-v1
echo   run.bat crit-stage-sidecar-v1
echo   run.bat crit-prod-sidecar-v1
echo   run.bat suite-dev-sidecar-v1
echo   run.bat suite-stage-sidecar-v1
echo   run.bat suite-prod-sidecar-v1
echo   run.bat crit-dev-legacy
echo   run.bat crit-stage-legacy
echo   run.bat crit-prod-legacy
echo   run.bat suite-dev-legacy
echo   run.bat suite-stage-legacy
echo   run.bat suite-prod-legacy
echo   run.bat ui-dev
echo   run.bat ui-stage
echo   run.bat ui-prod
exit /b 0
goto :end

:end

