#!/bin/bash

# Q Chatbot Scenario Test - Environment Setup Script
# This script automates the setup of the Python virtual environment and dependencies

set -e  # Exit on any error

# Colors for output
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m' # No Color

echo -e "${GREEN}========================================${NC}"
echo -e "${GREEN}Q Chatbot Scenario Test - Setup${NC}"
echo -e "${GREEN}========================================${NC}"
echo ""

# Check if Python 3 is installed
if ! command -v python3 &> /dev/null; then
    echo -e "${RED}Error: Python 3 is not installed. Please install Python 3.11 or higher.${NC}"
    exit 1
fi

# Check Python version (3.11+)
PYTHON_VERSION=$(python3 -c 'import sys; print(".".join(map(str, sys.version_info[:2])))')
PYTHON_MAJOR=$(echo $PYTHON_VERSION | cut -d. -f1)
PYTHON_MINOR=$(echo $PYTHON_VERSION | cut -d. -f2)

if [ "$PYTHON_MAJOR" -lt 3 ] || ([ "$PYTHON_MAJOR" -eq 3 ] && [ "$PYTHON_MINOR" -lt 11 ]); then
    echo -e "${RED}Error: Python 3.11 or higher is required. Found Python $PYTHON_VERSION${NC}"
    exit 1
fi

echo -e "${GREEN}✓ Python $PYTHON_VERSION detected${NC}"

# Get the directory where the script is located
SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
cd "$SCRIPT_DIR"

# Step 1: Create virtual environment
echo ""
echo -e "${YELLOW}Step 1: Creating virtual environment...${NC}"
if [ -d "venv" ]; then
    echo -e "${YELLOW}  Virtual environment already exists. Skipping creation.${NC}"
else
    python3 -m venv venv
    echo -e "${GREEN}  ✓ Virtual environment created${NC}"
fi

# Step 2: Activate virtual environment and upgrade pip
echo ""
echo -e "${YELLOW}Step 2: Upgrading pip...${NC}"
source venv/bin/activate
pip install --upgrade pip --quiet
echo -e "${GREEN}  ✓ pip upgraded${NC}"

# Step 3: Install dependencies
echo ""
echo -e "${YELLOW}Step 3: Installing dependencies from requirements.txt...${NC}"
if [ ! -f "requirements.txt" ]; then
    echo -e "${RED}  Error: requirements.txt not found${NC}"
    exit 1
fi

pip install -r requirements.txt
echo -e "${GREEN}  ✓ Dependencies installed${NC}"

# Step 4: Install Playwright browsers
echo ""
echo -e "${YELLOW}Step 4: Installing Playwright browsers...${NC}"
playwright install chromium
echo -e "${GREEN}  ✓ Playwright browsers installed${NC}"

# Step 5: Setup .env file
echo ""
echo -e "${YELLOW}Step 5: Setting up environment configuration...${NC}"
if [ ! -f ".env" ]; then
    if [ -f ".env.example" ]; then
        cp .env.example .env
        echo -e "${GREEN}  ✓ Created .env file from .env.example${NC}"
        echo -e "${YELLOW}  ⚠  Please edit .env file with your configuration${NC}"
    else
        echo -e "${YELLOW}  ⚠  .env.example not found. Skipping .env setup.${NC}"
    fi
else
    echo -e "${YELLOW}  .env file already exists. Skipping.${NC}"
fi

# Summary
echo ""
echo -e "${GREEN}========================================${NC}"
echo -e "${GREEN}Setup Complete!${NC}"
echo -e "${GREEN}========================================${NC}"
echo ""
echo -e "${YELLOW}Virtual environment is now active in this script session.${NC}"
echo ""
echo "To activate the virtual environment in your terminal, run:"
echo -e "  ${GREEN}source venv/bin/activate${NC}"
echo ""
echo "Or use this one-liner (copy and paste):"
echo -e "  ${GREEN}cd \"$SCRIPT_DIR\" && source venv/bin/activate${NC}"
echo ""
echo "Next steps:"
echo "  1. Activate the virtual environment (see command above)"
echo "  2. Edit .env file with your configuration:"
if [ ! -f ".env" ]; then
    echo -e "     ${YELLOW}cp .env.example .env${NC}"
fi
echo -e "     ${YELLOW}# Edit .env with your settings${NC}"
echo "  3. Run tests:"
echo -e "     ${YELLOW}pytest -v${NC}"
echo ""
echo -e "${GREEN}Note: The virtual environment will remain active until you run 'deactivate'${NC}"
echo ""

