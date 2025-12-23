"""
Configuration package for QAgent Scenario Tests

Provides:
- settings: Application settings with environment variable loading
- constants: HTTP timeouts, status codes, and other constants
- paths: Centralized path management
- mime_types: MIME type detection for file uploads
"""
from .settings import settings, Settings
from .constants import (
    HTTPTimeout,
    HTTPStatus,
    ACCEPTABLE_AUTH_STATUSES,
    JWTSettings,
    GraphQLSettings,
    TestSettings,
    LogSettings,
)
from .paths import (
    PROJECT_ROOT,
    ENV_FILE,
    TOKEN_FILE,
    TOKEN_LOCK_FILE,
    TEST_DATA_DIR,
    DOCUMENTS_DIR,
    SCREENSHOTS_DIR,
    get_screenshot_path,
    get_testdata_path,
    get_testrail_report_path,
)
from .mime_types import (
    MIME_TYPE_MAP,
    DEFAULT_MIME_TYPE,
    get_mime_type,
    is_supported_file_type,
    get_supported_extensions,
)

__all__ = [
    # Settings
    "settings",
    "Settings",
    # Constants
    "HTTPTimeout",
    "HTTPStatus",
    "ACCEPTABLE_AUTH_STATUSES",
    "JWTSettings",
    "GraphQLSettings",
    "TestSettings",
    "LogSettings",
    # Paths
    "PROJECT_ROOT",
    "ENV_FILE",
    "TOKEN_FILE",
    "TOKEN_LOCK_FILE",
    "TEST_DATA_DIR",
    "DOCUMENTS_DIR",
    "SCREENSHOTS_DIR",
    "get_screenshot_path",
    "get_testdata_path",
    "get_testrail_report_path",
    # MIME Types
    "MIME_TYPE_MAP",
    "DEFAULT_MIME_TYPE",
    "get_mime_type",
    "is_supported_file_type",
    "get_supported_extensions",
]