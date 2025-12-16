#!/usr/bin/env python3
"""
Q-Agent Scenario Test - Cross-Platform Setup Script

This script automates the setup of the Python virtual environment and dependencies
for Windows, macOS, and Linux.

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


def check_python_version():
    """Check if Python version is 3.11 or higher"""
    print_step(0, "Checking Python version...")

    version_info = sys.version_info
    version_str = f"{version_info.major}.{version_info.minor}.{version_info.micro}"

    if version_info.major < 3 or (version_info.major == 3 and version_info.minor < 11):
        print_error(f"Python 3.11 or higher is required. Found Python {version_str}")
        sys.exit(1)

    print_success(f"Python {version_str} detected")


def get_venv_paths():
    """Get virtual environment paths based on platform"""
    venv_dir = Path("venv")

    if platform.system() == "Windows":
        python_exe = venv_dir / "Scripts" / "python.exe"
        pip_exe = venv_dir / "Scripts" / "pip.exe"
        activate_cmd = str(venv_dir / "Scripts" / "activate.bat")
        activate_ps = str(venv_dir / "Scripts" / "Activate.ps1")
    else:
        python_exe = venv_dir / "bin" / "python"
        pip_exe = venv_dir / "bin" / "pip"
        activate_cmd = f"source {venv_dir / 'bin' / 'activate'}"
        activate_ps = None

    return {
        "dir": venv_dir,
        "python": python_exe,
        "pip": pip_exe,
        "activate_cmd": activate_cmd,
        "activate_ps": activate_ps
    }


def create_virtual_environment():
    """Create Python virtual environment"""
    print_step(1, "Creating virtual environment...")

    venv_paths = get_venv_paths()

    # Check if venv exists and is valid (both python and pip must exist)
    if venv_paths["dir"].exists():
        if venv_paths["python"].exists() and venv_paths["pip"].exists():
            print_warning("Virtual environment already exists. Skipping creation.")
            return venv_paths
        else:
            print_warning("Existing virtual environment is invalid. Recreating...")
            shutil.rmtree(venv_paths["dir"])

    try:
        subprocess.run([sys.executable, "-m", "venv", "venv"], check=True)
        print_success("Virtual environment created")
    except subprocess.CalledProcessError as e:
        print_error(f"Failed to create virtual environment: {e}")
        sys.exit(1)

    return venv_paths


def upgrade_pip(venv_paths):
    """Upgrade pip in virtual environment"""
    print_step(2, "Upgrading pip...")

    try:
        subprocess.run(
            [str(venv_paths["python"]), "-m", "pip", "install", "--upgrade", "pip", "--quiet"],
            check=True
        )
        print_success("pip upgraded")
    except subprocess.CalledProcessError as e:
        print_error(f"Failed to upgrade pip: {e}")
        sys.exit(1)


def install_dependencies(venv_paths):
    """Install dependencies from requirements.txt"""
    print_step(3, "Installing dependencies from requirements.txt...")

    if not Path("requirements.txt").exists():
        print_error("requirements.txt not found")
        sys.exit(1)

    try:
        # Show progress for dependency installation
        subprocess.run(
            [str(venv_paths["pip"]), "install", "-r", "requirements.txt"],
            check=True
        )
        print_success("Dependencies installed")
    except subprocess.CalledProcessError as e:
        print_error(f"Failed to install dependencies: {e}")
        sys.exit(1)


def install_playwright_browsers(venv_paths):
    """Install Playwright browsers"""
    print_step(4, "Installing Playwright browsers...")

    try:
        subprocess.run(
            [str(venv_paths["python"]), "-m", "playwright", "install", "chromium"],
            check=True
        )
        print_success("Playwright browsers installed")
    except subprocess.CalledProcessError as e:
        print_warning(f"Failed to install Playwright browsers: {e}")
        print_warning("You can install manually later with: playwright install chromium")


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


def print_next_steps(venv_paths):
    """Print next steps for the user"""
    print_header("Setup Complete!")

    print(f"{Colors.BLUE}To activate the virtual environment:{Colors.NC}\n")

    if platform.system() == "Windows":
        print(f"  {Colors.GREEN}CMD:{Colors.NC}")
        print(f"    {venv_paths['activate_cmd']}\n")
        print(f"  {Colors.GREEN}PowerShell:{Colors.NC}")
        print(f"    {venv_paths['activate_ps']}\n")
    else:
        print(f"  {Colors.GREEN}{venv_paths['activate_cmd']}{Colors.NC}\n")

    print(f"{Colors.BLUE}Next steps:{Colors.NC}")
    print("  1. Activate the virtual environment (see command above)")
    print("  2. Edit .env file with your configuration:")
    if not Path(".env").exists():
        if platform.system() == "Windows":
            print(f"     {Colors.YELLOW}copy .env.example .env{Colors.NC}")
        else:
            print(f"     {Colors.YELLOW}cp .env.example .env{Colors.NC}")
    print(f"     {Colors.YELLOW}# Edit .env with your settings{Colors.NC}")
    print("  3. Run tests:")
    
    if platform.system() == "Windows":
        print(f"     {Colors.GREEN}Using run.bat script (recommended):{Colors.NC}")
        print(f"     {Colors.YELLOW}run.bat critical-dev{Colors.NC}     # Run critical tests in dev")
        print(f"     {Colors.YELLOW}run.bat full-stage{Colors.NC}      # Run full suite in stage")
        print(f"     {Colors.YELLOW}run.bat ui{Colors.NC}               # Run UI tests in dev")
    else:
        print(f"     {Colors.GREEN}Using run.sh script (recommended):{Colors.NC}")
        print(f"     {Colors.YELLOW}./run.sh critical-dev{Colors.NC}     # Run critical tests in dev")
        print(f"     {Colors.YELLOW}./run.sh full-stage{Colors.NC}      # Run full suite in stage")
        print(f"     {Colors.YELLOW}./run.sh ui{Colors.NC}               # Run UI tests in dev")
    
    print(f"     {Colors.GREEN}Or using pytest directly:{Colors.NC}")
    print(f"     {Colors.YELLOW}pytest tests/langwatch-scenarios/ --dev -v{Colors.NC}")
    print(f"     {Colors.YELLOW}pytest -m critical --dev -v{Colors.NC}")
    print()


def main():
    """Main setup function"""
    print_header("Q-Agent Scenario Test - Setup")

    # Change to script directory
    script_dir = Path(__file__).parent
    os.chdir(script_dir)

    # Run setup steps
    check_python_version()
    venv_paths = create_virtual_environment()
    upgrade_pip(venv_paths)
    install_dependencies(venv_paths)
    install_playwright_browsers(venv_paths)
    setup_env_file()

    # Print next steps
    print_next_steps(venv_paths)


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
