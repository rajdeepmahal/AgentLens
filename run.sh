#!/bin/bash
# Simple test runner script for Q-Agent Test Framework
# Usage: ./run.sh [command]

# Parse command first to handle help without activating venv
case "$1" in
    -help|--help|help|"")
        # Show help without activating venv
        echo "Q-Agent Test Framework - Simple Test Runner"
        echo ""
        echo "Usage: ./run.sh [command]"
        echo ""
        echo "Commands:"
        echo "  crit-dev-sidecar-v1             - Run critical tests in dev (parallel, sidecar-v1, streaming)"
        echo "  crit-stage-sidecar-v1           - Run critical tests in stage (parallel, sidecar-v1, streaming)"
        echo "  crit-prod-sidecar-v1            - Run critical tests in prod (parallel, sidecar-v1, streaming)"
        echo "  suite-dev-sidecar-v1            - Run full suite in dev (parallel, sidecar-v1, streaming)"
        echo "  suite-stage-sidecar-v1          - Run full suite in stage (parallel, sidecar-v1, streaming)"
        echo "  suite-prod-sidecar-v1           - Run full suite in prod (parallel, sidecar-v1, streaming)"
        echo "  crit-dev-legacy                 - Run critical tests in dev (parallel, legacy backend, no streaming)"
        echo "  crit-stage-legacy               - Run critical tests in stage (parallel, legacy backend, no streaming)"
        echo "  crit-prod-legacy                - Run critical tests in prod (parallel, legacy backend, no streaming)"
        echo "  suite-dev-legacy                - Run full suite in dev (parallel, legacy backend, no streaming)"
        echo "  suite-stage-legacy              - Run full suite in stage (parallel, legacy backend, no streaming)"
        echo "  suite-prod-legacy               - Run full suite in prod (parallel, legacy backend, no streaming)"
        echo "  ui-dev                          - Run UI tests in dev environment"
        echo "  ui-stage                        - Run UI tests in stage environment"
        echo "  ui-prod                         - Run UI tests in production environment "
        echo ""
        echo "Examples:"
        echo "  ./run.sh crit-dev-sidecar-v1"
        exit 0
        ;;
esac

# Activate virtual environment for actual test commands
source venv/bin/activate

# Parse command again for test execution
case "$1" in
    crit-dev-sidecar-v1)
        echo "Running critical tests in dev environment in parallel (sidecar-v1, streaming)..."
        pytest -v -s --dev --q-version=sidecar-v1 --stream=true -m critical -n 5
        ;;
    crit-stage-sidecar-v1)
        echo "Running critical tests in stage environment in parallel (sidecar-v1, streaming)..."
        pytest -v -s --stage --q-version=sidecar-v1 --stream=true -m critical -n 5
        ;;
    crit-prod-sidecar-v1)
        echo "Running critical tests in production environment in parallel (sidecar-v1, streaming)..."
        pytest -v -s --prod --q-version=sidecar-v1 --stream=true -m critical -n 5
        ;;
    suite-dev-sidecar-v1)
        echo "Running full suite in dev environment in parallel (sidecar-v1, streaming)..."
        pytest -v -s --dev --q-version=sidecar-v1 --stream=true -m full -n 5
        ;;
    suite-stage-sidecar-v1)
        echo "Running full suite in stage environment in parallel (sidecar-v1, streaming)..."
        pytest -v -s --stage --q-version=sidecar-v1 --stream=true -m full -n 5
        ;;
    suite-prod-sidecar-v1)
        echo "Running full suite in production environment in parallel (sidecar-v1, streaming)..."
        pytest -v -s --prod --q-version=sidecar-v1 --stream=true -m full -n 5
        ;;
    crit-dev-legacy)
        echo "Running critical tests in dev environment in parallel (legacy backend, no streaming)..."
        pytest -v -s --dev --q-version=legacy --stream=false -m critical -n 5
        ;;
    crit-stage-legacy)
        echo "Running critical tests in stage environment in parallel (legacy backend, no streaming)..."
        pytest -v -s --stage --q-version=legacy --stream=false -m critical -n 5
        ;;
    crit-prod-legacy)
        echo "Running critical tests in production environment in parallel (legacy backend, no streaming)..."
        pytest -v -s --prod --q-version=legacy --stream=false -m critical -n 5
        ;;
    suite-dev-legacy)
        echo "Running full suite in dev environment in parallel (legacy backend, no streaming)..."
        pytest -v -s --dev --q-version=legacy --stream=false -m full -n 5
        ;;
    suite-stage-legacy)
        echo "Running full suite in stage environment in parallel (legacy backend, no streaming)..."
        pytest -v -s --stage --q-version=legacy --stream=false -m full -n 5
        ;;
    suite-prod-legacy)
        echo "Running full suite in production environment in parallel (legacy backend, no streaming)..."
        pytest -v -s --prod --q-version=legacy --stream=false -m full -n 5
        ;;
    ui-dev)
        echo "Running UI tests in dev environment..."
        pytest -v -s --dev -m ui
        ;;
    ui-stage)
        echo "Running UI tests in stage environment..."
        pytest -v -s --stage -m ui
        ;;
    ui-prod)
        echo "Running UI tests in production environment..."
        pytest -v -s --prod -m ui
        ;;
    *)
        echo "Unknown command: $1"
        echo "Run './run.sh --help' for available commands"
        exit 1
        ;;
esac

