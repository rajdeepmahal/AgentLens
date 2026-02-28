"""
Centralized path management for Q-Agent Test Framework

Provides a single source of truth for all file paths used in the framework.
"""
from pathlib import Path


# ============================================================================
# Project Root Directory
# ============================================================================
PROJECT_ROOT = Path(__file__).parent.parent.resolve()


# ============================================================================
# Configuration Paths
# ============================================================================
ENV_FILE = PROJECT_ROOT / ".env"


# ============================================================================
# Test Data Paths
# ============================================================================
TEST_DATA_DIR = PROJECT_ROOT / "testdata"
DOCUMENTS_DIR = TEST_DATA_DIR / "documents"


# ============================================================================
# Test Output Paths
# ============================================================================
LOGS_DIR = PROJECT_ROOT / "logs"
CONVERSATION_LOGS_DIR = LOGS_DIR / "conversations"
SCENARIO_JSONL_DIR = LOGS_DIR / "scenario-jsonl"


# ============================================================================
# Source Code Paths
# ============================================================================
SRC_DIR = PROJECT_ROOT / "src"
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
