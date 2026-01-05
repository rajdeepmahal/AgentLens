#!/usr/bin/env python3
"""
Q-Agent Scenario Test - Setup Script (using uv)

This script automates the setup using uv for fast dependency installation.

Prerequisites:
    Install uv: curl -LsSf https://astral.sh/uv/install.sh | sh
    Or: pip install uv

Usage:
    python setup.py
    python3 setup.py
"""

import sys
import os
import subprocess
import platform
from pathlib import Path
import shutil


class Colors:
    """ANSI color codes for terminal output (works on most terminals)"""
    GREEN = '\033[0;32m'
    YELLOW = '\033[1;33m'
    RED = '\033[0;31m'
    BLUE = '\033[0;34m'
    NC = '\033[0m'  # No Color

    @staticmethod
    def strip_if_windows():
        """Strip colors on Windows CMD (but keep for PowerShell/Terminal)"""
        if platform.system() == 'Windows' and not os.environ.get('WT_SESSION'):
            Colors.GREEN = Colors.YELLOW = Colors.RED = Colors.BLUE = Colors.NC = ''


def print_header(message):
    """Print a formatted header message"""
    Colors.strip_if_windows()
    print(f"\n{Colors.GREEN}{'=' * 60}{Colors.NC}")
    print(f"{Colors.GREEN}{message}{Colors.NC}")
    print(f"{Colors.GREEN}{'=' * 60}{Colors.NC}\n")


def print_step(step_num, message):
    """Print a formatted step message"""
    print(f"\n{Colors.YELLOW}Step {step_num}: {message}{Colors.NC}")


def print_success(message):
    """Print a success message"""
    print(f"{Colors.GREEN}  ✓ {message}{Colors.NC}")


def print_error(message):
    """Print an error message"""
    print(f"{Colors.RED}  ✗ {message}{Colors.NC}")


def print_warning(message):
    """Print a warning message"""
    print(f"{Colors.YELLOW}  ⚠  {message}{Colors.NC}")


def check_uv_installed():
    """Check if uv is installed"""
    print_step(0, "Checking if uv is installed...")

    try:
        result = subprocess.run(["uv", "--version"], capture_output=True, text=True, check=True)
        version = result.stdout.strip()
        print_success(f"uv detected: {version}")
        return True
    except (subprocess.CalledProcessError, FileNotFoundError):
        print_error("uv is not installed. Please install it first:")
        if platform.system() == "Windows":
            print("  PowerShell: powershell -c \"irm https://astral.sh/uv/install.ps1 | iex\"")
        else:
            print("  macOS/Linux: curl -LsSf https://astral.sh/uv/install.sh | sh")
        print("  Or: pip install uv")
        sys.exit(1)


def check_python_version():
    """Check if Python version is 3.11 or higher"""
    print_step(1, "Checking Python version...")

    version_info = sys.version_info
    version_str = f"{version_info.major}.{version_info.minor}.{version_info.micro}"

    if version_info.major < 3 or (version_info.major == 3 and version_info.minor < 11):
        print_error(f"Python 3.11 or higher is required. Found Python {version_str}")
        sys.exit(1)

    print_success(f"Python {version_str} detected")


def create_virtual_environment():
    """Create Python virtual environment using uv"""
    print_step(2, "Creating virtual environment with uv...")

    venv_dir = Path(".venv")

    # Check if venv already exists
    if venv_dir.exists():
        print_warning("Virtual environment already exists. Skipping creation.")
        return

    try:
        subprocess.run(["uv", "venv"], check=True)
        print_success("Virtual environment created")
    except subprocess.CalledProcessError as e:
        print_error(f"Failed to create virtual environment: {e}")
        sys.exit(1)


def install_dependencies():
    """Install dependencies from pyproject.toml using uv sync"""
    print_step(3, "Installing dependencies from pyproject.toml...")

    if not Path("pyproject.toml").exists():
        print_error("pyproject.toml not found")
        sys.exit(1)

    try:
        # uv sync creates venv if needed and installs all dependencies from lock file
        subprocess.run(
            ["uv", "sync"],
            check=True
        )
        print_success("Dependencies installed")
    except subprocess.CalledProcessError as e:
        print_error(f"Failed to install dependencies: {e}")
        sys.exit(1)


def install_playwright_browsers():
    """Install Playwright browsers using uv"""
    print_step(4, "Installing Playwright browsers...")

    try:
        subprocess.run(
            ["uv", "run", "playwright", "install", "chromium"],
            check=True
        )
        print_success("Playwright browsers installed")
    except subprocess.CalledProcessError as e:
        print_warning(f"Failed to install Playwright browsers: {e}")
        print_warning("You can install manually later with: uv run playwright install chromium")


def setup_env_file():
    """Setup .env file from .env.example"""
    print_step(5, "Setting up environment configuration...")

    env_file = Path(".env")
    env_example = Path(".env.example")

    if env_file.exists():
        print_warning(".env file already exists. Skipping.")
        return

    if env_example.exists():
        shutil.copy(env_example, env_file)
        print_success("Created .env file from .env.example")
        print_warning("Please edit .env file with your configuration")
    else:
        print_warning(".env.example not found. Skipping .env setup.")


def print_next_steps():
    """Print next steps for the user"""
    print_header("Setup Complete!")

    print(f"{Colors.BLUE}Next steps:{Colors.NC}")
    print("  1. Edit .env file with your configuration:")
    if not Path(".env").exists():
        if platform.system() == "Windows":
            print(f"     {Colors.YELLOW}copy .env.example .env{Colors.NC}")
        else:
            print(f"     {Colors.YELLOW}cp .env.example .env{Colors.NC}")
    print(f"     {Colors.YELLOW}# Edit .env with your settings{Colors.NC}")
    print("  2. Run tests using uv:")
    print(f"     {Colors.YELLOW}uv run pytest tests/langwatch-scenarios/ -m critical --dev -v -n 5{Colors.NC}  # Critical tests")
    print(f"     {Colors.YELLOW}uv run pytest tests/langwatch-scenarios/ -m full --dev -v -n 5{Colors.NC}      # Full suite")
    print(f"     {Colors.YELLOW}uv run pytest tests/langwatch-scenarios/ -k '21398569' --dev -v{Colors.NC}      # Specific test")
    print()
    print(f"{Colors.BLUE}Note:{Colors.NC} uv automatically manages the virtual environment.")
    print(f"     No need to activate manually - just use 'uv run' prefix.")
    print()


def main():
    """Main setup function"""
    print_header("Q-Agent Scenario Test - Setup")

    # Change to script directory
    script_dir = Path(__file__).parent
    os.chdir(script_dir)

    # Run setup steps
    check_uv_installed()
    check_python_version()
    create_virtual_environment()
    install_dependencies()
    install_playwright_browsers()
    setup_env_file()

    # Print next steps
    print_next_steps()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print(f"\n\n{Colors.YELLOW}Setup interrupted by user.{Colors.NC}")
        sys.exit(1)
    except Exception as e:
        print(f"\n\n{Colors.RED}Unexpected error: {e}{Colors.NC}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
