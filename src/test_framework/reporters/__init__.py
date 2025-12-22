"""
TestRail reporter for pytest
"""
from .testrail_reporter import *

__all__ = [
    'pytest_runtest_logreport',
    'pytest_sessionfinish',
]

