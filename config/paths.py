"""
Centralized path management for Q-Agent Test Framework

Provides a single source of truth for all file paths used in the framework.
Eliminates the need for Path(__file__).parent.parent.parent anti-pattern.
"""
from pathlib import Path


# ============================================================================
# Project Root Directory
# ============================================================================
# This is the single source of truth for the project root
# All other paths are derived from this
PROJECT_ROOT = Path(__file__).parent.parent.resolve()


# ============================================================================
# Configuration Paths
# ============================================================================
ENV_FILE = PROJECT_ROOT / ".env"
PYTEST_INI = PROJECT_ROOT / "pytest.ini"


# ============================================================================
# Authentication & Token Paths
# ============================================================================
TOKEN_FILE = PROJECT_ROOT / ".q4_token"
TOKEN_LOCK_FILE = PROJECT_ROOT / ".q4_token.lock"


# ============================================================================
# Test Data Paths
# ============================================================================
TEST_DATA_DIR = PROJECT_ROOT / "testdata"
DOCUMENTS_DIR = TEST_DATA_DIR / "documents"


# ============================================================================
# Test Output Paths
# ============================================================================
SCREENSHOTS_DIR = PROJECT_ROOT / "screenshots"
TESTRAIL_REPORTS_DIR = PROJECT_ROOT
LOGS_DIR = PROJECT_ROOT / "logs"
CONVERSATION_LOGS_DIR = LOGS_DIR / "conversations"
SCENARIO_JSONL_DIR = LOGS_DIR / "scenario-jsonl"


# ============================================================================
# Source Code Paths
# ============================================================================
SRC_DIR = PROJECT_ROOT / "src"
TESTS_DIR = PROJECT_ROOT / "tests"
CONFIG_DIR = PROJECT_ROOT / "config"


# ============================================================================
# Helper Functions
# ============================================================================
def ensure_directory_exists(path: Path) -> Path:
    """
    Ensure a directory exists, creating it if necessary.
    
    Args:
        path: Path to directory
    
    Returns:
        The path (for chaining)
    """
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_screenshot_path(subfolder: str = "") -> Path:
    """
    Get path for screenshots with optional subfolder.
    Creates directory if it doesn't exist.
    
    Args:
        subfolder: Optional subfolder name (e.g., "fileupload")
    
    Returns:
        Path to screenshots directory
    """
    if subfolder:
        path = SCREENSHOTS_DIR / subfolder
    else:
        path = SCREENSHOTS_DIR
    
    return ensure_directory_exists(path)


def get_testdata_path(filename: str) -> Path:
    """
    Get full path to a test data file.
    
    Args:
        filename: Name of test data file (can include subdirectories)
    
    Returns:
        Full path to test data file
    
    Example:
        >>> get_testdata_path("documents/test.pdf")
        PosixPath('/path/to/project/testdata/documents/test.pdf')
    """
    return TEST_DATA_DIR / filename


def get_testrail_report_path(suite_id: int, project_id: int) -> Path:
    """
    Get path for TestRail report JSON file.
    
    Args:
        suite_id: TestRail suite ID
        project_id: TestRail project ID
    
    Returns:
        Path to TestRail report file
    """
    return TESTRAIL_REPORTS_DIR / f"testrail-{suite_id}-{project_id}-report.json"

