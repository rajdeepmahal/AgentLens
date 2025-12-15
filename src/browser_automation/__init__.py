"""
Browser automation for Q4 Platform and Q Agent UI

This package contains browser automation utilities for:
- Q4 Platform login
- Token fetching from browser localStorage
- File upload UI interactions
"""
from .login import q4_platform_login
from .token_fetcher import Q4TokenFetcher
from .file_upload import FileUploadHelper

__all__ = [
    'q4_platform_login',
    'Q4TokenFetcher',
    'FileUploadHelper',
]


