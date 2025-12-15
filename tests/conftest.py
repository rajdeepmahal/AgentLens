"""
Pytest configuration and fixtures for Q Agent Test Framework

This file imports test framework components from src/test_framework/:
- fixtures/: Token fetching, browser management, test data paths
- hooks/: Pytest hooks for CLI options and configuration
- patches/: Workarounds for third-party bugs

All fixtures are automatically discovered by pytest through imports.
"""
import logging

logger = logging.getLogger(__name__)

# Apply patches for third-party bugs
from src.test_framework.patches import apply_judge_agent_patch
apply_judge_agent_patch()

# Import pytest hooks (pytest_addoption, pytest_configure, pytest_sessionstart)
from src.test_framework.hooks.pytest_hooks import *

# Import all fixtures (pytest discovers them automatically)
from src.test_framework.fixtures import *

# Import TestRail reporter hooks (pytest_runtest_logreport, pytest_sessionfinish)
import sys
from pathlib import Path
# Add project root to path so pytest_reporter can be imported
project_root = Path(__file__).parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))
from pytest_reporter import *

# That's it! The conftest is now clean and maintainable.
# - Test framework code is in src/test_framework/
# - Test files are in tests/
# - Each module has a single, clear responsibility
