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
        echo "  critical-dev-parallel     - Run critical tests in dev environment in parallel"
        echo "  critical-stage-parallel   - Run critical tests in stage environment in parallel"
        echo "  critical-prod-parallel    - Run critical tests in production environment in parallel"
        echo "  full-dev-parallel         - Run full test suite in dev environment in parallel"
        echo "  full-stage-parallel       - Run full test suite in stage environment in parallel"
        echo "  full-prod-parallel        - Run full test suite in production environment in parallel"
        echo "  ui-dev                    - Run UI tests in dev environment"
        echo "  ui-stage                  - Run UI tests in stage environment"
        echo "  ui-prod                   - Run UI tests in production environment"
        echo ""
        echo "Examples:"
        echo "  ./run.sh critical-dev-parallel"
        echo "  ./run.sh critical-stage-parallel"
        echo "  ./run.sh full-dev-parallel"
        echo "  ./run.sh ui-dev"
        exit 0
        ;;
esac

# Activate virtual environment for actual test commands
source venv/bin/activate

# Parse command again for test execution
case "$1" in
    critical-dev-parallel)
        echo "Running critical tests in dev environment in parallel..."
        pytest -v -s --dev -m critical -n 4
        ;;
    critical-stage-parallel)
        echo "Running critical tests in stage environment in parallel..."
        pytest -v -s --stage -m critical -n 4
        ;;
    critical-prod-parallel)
        echo "Running critical tests in production environment in parallel..."
        pytest -v -s --prod -m critical -n 4
        ;;
    full-dev-parallel)
        echo "Running full suite in dev environment in parallel..."
        pytest -v -s --dev -m full -n 4
        ;;
    full-stage-parallel)
        echo "Running full suite in stage environment in parallel..."
        pytest -v -s --stage -m full -n 4
        ;;
    full-prod-parallel)
        echo "Running full suite in production environment in parallel..."
        pytest -v -s --prod -m full -n 4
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

