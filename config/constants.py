"""
Configuration constants for Q-Agent Test Framework

Centralizes magic numbers and strings to eliminate duplication
and improve maintainability.
"""
from enum import IntEnum


# ============================================================================
# HTTP Timeouts (seconds)
# ============================================================================
class HTTPTimeout:
    """HTTP timeout constants in seconds"""
    
    # API request timeouts
    DEFAULT_API = 120.0          # Default timeout for QAgent/EDS API calls
    API_AVAILABILITY_CHECK = 10.0  # Quick health check timeout
    
    # Browser automation timeouts
    LOGIN_PAGE_LOAD = 30.0       # Page load during login
    TOKEN_EXTRACTION_WAIT = 2.0  # Wait for localStorage after login
    PEER_NEWS_BUTTON = 30.0      # Wait for peer news button (login verification)
    
    # File upload timeouts
    S3_UPLOAD = 120.0            # S3 PUT request timeout


# ============================================================================
# HTTP Status Codes
# ============================================================================
class HTTPStatus(IntEnum):
    """HTTP status codes used in the framework"""
    
    # Success
    OK = 200
    CREATED = 201
    
    # Client errors
    BAD_REQUEST = 400
    UNAUTHORIZED = 401
    FORBIDDEN = 403
    NOT_FOUND = 404
    METHOD_NOT_ALLOWED = 405
    
    # Server errors
    INTERNAL_SERVER_ERROR = 500
    BAD_GATEWAY = 502
    SERVICE_UNAVAILABLE = 503


# Status codes that indicate API is available (even if auth is required)
ACCEPTABLE_AUTH_STATUSES = frozenset([
    HTTPStatus.OK,
    HTTPStatus.CREATED,
    HTTPStatus.UNAUTHORIZED,  # Expected - auth fixture will handle login
    HTTPStatus.FORBIDDEN,     # Expected - auth fixture will handle login
])


# ============================================================================
# JWT Token Settings
# ============================================================================
class JWTSettings:
    """JWT token configuration"""
    
    # Buffer time before token expiry to trigger refresh (5 minutes)
    EXPIRY_BUFFER_SECONDS = 300
    
    # Minimum number of JWT parts (header.payload.signature)
    MIN_JWT_PARTS = 2


# ============================================================================
# GraphQL Settings
# ============================================================================
class GraphQLSettings:
    """GraphQL operation settings"""
    
    # Default operation timeout (seconds)
    DEFAULT_TIMEOUT = 120.0
    
    # Retry settings
    RETRY_ON_401 = True
    MAX_RETRIES = 1  # Only retry once after token refresh


# ============================================================================
# Test Framework Settings
# ============================================================================
class TestSettings:
    """Test execution settings"""
    
    # Default pytest-xdist worker count (auto-detect)
    DEFAULT_WORKER_COUNT = "auto"
    
    # TestRail integration
    TESTRAIL_SUITE_ID = 27
    TESTRAIL_PROJECT_ID = 64258


# ============================================================================
# Logging Settings
# ============================================================================
class LogSettings:
    """Logging configuration"""
    
    # Default log level
    DEFAULT_LEVEL = "INFO"
    
    # Log format
    FORMAT = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

