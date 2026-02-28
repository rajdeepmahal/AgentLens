"""
TestRail reporter for pytest (with scenario log merge).
"""
import os
from . import testrail_reporter as _testrail
from src.test_helpers.scenario_logger import merge_worker_logs


def pytest_runtest_logreport(report):
    return _testrail.pytest_runtest_logreport(report)


def pytest_testnodedown(node, error):
    """Aggregate TestRail results from xdist workers on the master process."""
    return _testrail.pytest_testnodedown(node, error)


def pytest_sessionfinish(session, exitstatus):
    _testrail.pytest_sessionfinish(session, exitstatus)
    if os.getenv("PYTEST_XDIST_WORKER"):
        return
    merge_worker_logs()


__all__ = [
    "pytest_runtest_logreport",
    "pytest_testnodedown",
    "pytest_sessionfinish",
]
