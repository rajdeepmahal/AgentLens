"""
Centralized path management for Q-Agent Evaluation Framework.
"""
from pathlib import Path


# ============================================================================
# Project Root Directory
# ============================================================================
PROJECT_ROOT = Path(__file__).parent.parent.resolve()


# ============================================================================
# Test Data Paths (used by scenario_loader fallback for relative file_attachment)
# ============================================================================
TEST_DATA_DIR = PROJECT_ROOT / "testdata"


# ============================================================================
# Scenario Output Paths (used by scenario_logger for JSONL output)
# ============================================================================
SCENARIO_JSONL_DIR = PROJECT_ROOT / "logs" / "scenario-jsonl"


# ============================================================================
# Helper Functions
# ============================================================================
def get_testdata_path(filename: str) -> Path:
    """
    Get full path to a test data file.

    Args:
        filename: Name of test data file (can include subdirectories)

    Returns:
        Full path to test data file
    """
    return TEST_DATA_DIR / filename
