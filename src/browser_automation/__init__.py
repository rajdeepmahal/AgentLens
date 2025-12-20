"""
Browser automation for Q4 Platform and Q Agent UI

This package contains browser automation utilities for:
- Q4 Platform login
- Token fetching from browser localStorage
"""
from .login import q4_platform_login
from .token_fetcher import Q4TokenFetcher

__all__ = [
    'q4_platform_login',
    'Q4TokenFetcher',
]


