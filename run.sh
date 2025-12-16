#!/bin/bash
# Simple test runner script for Q-Agent Test Framework
# Usage: ./run.sh [command]

# Activate virtual environment
source venv/bin/activate

# Parse command
case "$1" in
    critical-dev)
        echo "Running critical tests in dev environment..."
        pytest -v -s --dev -m critical
        ;;
    critical-stage)
        echo "Running critical tests in stage environment..."
        pytest -v -s --stage -m critical
        ;;
    critical-prod)
        echo "Running critical tests in production environment..."
        pytest -v -s --prod -m critical
        ;;
    full-dev)
        echo "Running full suite in dev environment..."
        pytest -v -s --dev -m full
        ;;
    full-stage)
        echo "Running full suite in stage environment..."
        pytest -v -s --stage -m full
        ;;
    full-prod)
        echo "Running full suite in production environment..."
        pytest -v -s --prod -m full
        ;;
    ui)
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
        echo "Q-Agent Test Framework - Simple Test Runner"
        echo ""
        echo "Usage: ./run.sh [command]"
        echo ""
        echo "Commands:"
        echo "  critical-dev     - Run critical tests in dev environment"
        echo "  critical-stage   - Run critical tests in stage environment"
        echo "  critical-prod    - Run critical tests in production environment"
        echo "  full-dev         - Run full test suite in dev environment"
        echo "  full-stage       - Run full test suite in stage environment"
        echo "  full-prod        - Run full test suite in production environment"
        echo "  ui-dev           - Run UI tests in dev environment"
        echo "  ui-stage         - Run UI tests in stage environment"
        echo "  ui-prod          - Run UI tests in production environment"
        echo ""
        echo "Examples:"
        echo "  ./run.sh critical-dev"
        echo "  ./run.sh full-stage"
        ;;
esac

