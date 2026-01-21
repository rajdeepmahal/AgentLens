"""
Pytest plugin for TestRail reporting.
Generates JSON report files compatible with q4mobile/stratus-testrail-reporter GitHub Action.

Supports pytest-xdist parallel execution:
- Workers collect results and send them to master via workeroutput
- Master aggregates results from all workers in pytest_testnodedown
- Final report is written only by master in pytest_sessionfinish
"""
import json
import re
import os
from pathlib import Path
from typing import Dict, List, Optional
# Note: Environment variables are already loaded by pytest_configure hook
# No need to load .env file - it's been deprecated in favor of environment/.env.{dev|stage|prod}


class TestRailTestStatus:
    """TestRail status IDs"""
    PASS = 1
    BLOCKED = 2
    UNTESTED = 3
    RETEST = 4
    FAILED = 5


# Global state for collecting results
_testrail_results: List[Dict[str, any]] = []
_case_id_regex = re.compile(r'\d{6,9}')  # Match 6-9 digit TestRail case IDs

# Key used to transfer results from xdist workers to master
_XDIST_RESULTS_KEY = "testrail_results"


def extract_case_id(text: str) -> Optional[int]:
    """Extract TestRail case ID from test name or nodeid"""
    match = _case_id_regex.search(text)
    if match:
        return int(match.group())
    return None


def get_testrail_status_id(pytest_outcome: str, was_skipped: bool = False) -> int:
    """
    Map pytest status to TestRail status ID

    TestRail statusIds: (1 = pass, 2 = blocked, 3 = Untested, 4 = retest, 5 = fail)
    Source: https://support.gurock.com/hc/en-us/articles/7077935129364-Statuses
    """
    if was_skipped:
        return TestRailTestStatus.BLOCKED

    status_map = {
        "passed": TestRailTestStatus.PASS,
        "failed": TestRailTestStatus.FAILED,
        "skipped": TestRailTestStatus.BLOCKED,
        "error": TestRailTestStatus.FAILED,  # Setup/teardown errors
    }

    return status_map.get(pytest_outcome, TestRailTestStatus.UNTESTED)


def format_comment(report) -> str:
    """Format error message or status for TestRail comment"""
    if report.outcome == "passed":
        return "Test passed successfully."

    if hasattr(report, 'longrepr') and report.longrepr:
        error_str = str(report.longrepr)
        # Truncate if too long (TestRail may have limits)
        return error_str[:500] if len(error_str) > 500 else error_str
    return report.outcome


def pytest_runtest_logreport(report):
    """Hook called for each test report - collects TestRail results"""
    # Only process when test is finished (not setup/teardown)
    if report.when != "call":
        return

    # Extract case ID from test name
    test_name = report.nodeid.split("::")[-1]  # Get just the test function name
    case_id = extract_case_id(test_name)

    # Also try extracting from full nodeid (in case ID is in file name)
    if not case_id:
        case_id = extract_case_id(report.nodeid)

    if case_id:
        status_id = get_testrail_status_id(
            report.outcome,
            was_skipped=report.outcome == "skipped"
        )

        # Remove duplicate results (last result wins, similar to Playwright reporter)
        global _testrail_results
        _testrail_results = [
            r for r in _testrail_results if r["case_id"] != case_id
        ]

        # Add new result
        _testrail_results.append({
            "case_id": case_id,
            "status_id": status_id,
            "comment": format_comment(report)
        })


def _is_xdist_worker(session) -> bool:
    """Check if running as an xdist worker process
    
    Workers have 'workerinput' attribute on session.config (data received from master).
    They also have 'workeroutput' for sending data back to master.
    """
    return hasattr(session.config, "workerinput")


def pytest_testnodedown(node, error):
    """
    Called on master when a worker node shuts down.
    Aggregates TestRail results from worker into master's collection.
    
    This hook only runs on the master process in xdist mode.
    """
    global _testrail_results
    
    # Get results sent from worker via workeroutput
    # node.workeroutput is the dict populated by worker's pytest_sessionfinish
    worker_results = getattr(node, "workeroutput", {}).get(_XDIST_RESULTS_KEY, [])
    
    if worker_results:
        # Merge worker results, deduplicating by case_id (last result wins)
        for result in worker_results:
            case_id = result.get("case_id")
            if case_id:
                # Remove existing result for this case_id
                _testrail_results = [r for r in _testrail_results if r.get("case_id") != case_id]
                _testrail_results.append(result)


def pytest_sessionfinish(session, exitstatus):
    """Write JSON report file when test session finishes
    
    Handles both single-process and xdist parallel execution:
    - Single process: writes report directly
    - xdist worker: sends results to master via workeroutput, then exits
    - xdist master: writes aggregated report (collected via pytest_testnodedown)
    """
    global _testrail_results

    # If running as xdist worker, send results to master and exit
    # Workers have both workerinput (from master) and workeroutput (to master)
    if _is_xdist_worker(session):
        # Send collected results to master via workeroutput
        # workeroutput is automatically synced to master when worker finishes
        if _testrail_results:
            session.config.workeroutput[_XDIST_RESULTS_KEY] = _testrail_results
        return

    if not _testrail_results:
        return

    # Get project/suite IDs from environment (optional - must be set in environment/.env.{dev|stage|prod} to enable reporting)
    project_id_str = os.getenv("TESTRAIL_PROJECT_ID")
    suite_id_str = os.getenv("TESTRAIL_SUITE_ID")

    # If not set, reporting is disabled
    if not project_id_str or not suite_id_str:
        print(f"\n⚠️  TestRail reporting disabled: TESTRAIL_PROJECT_ID or TESTRAIL_SUITE_ID not set")
        print(f"   TESTRAIL_PROJECT_ID={project_id_str or 'not set'}, TESTRAIL_SUITE_ID={suite_id_str or 'not set'}")
        return

    # Convert to integers (will raise ValueError if invalid, which is fine - fail fast)
    try:
        project_id = int(project_id_str)
        suite_id = int(suite_id_str)
    except ValueError as e:
        print(f"\n❌ TestRail reporting error: Invalid ID format")
        print(f"   TESTRAIL_PROJECT_ID={project_id_str}, TESTRAIL_SUITE_ID={suite_id_str}")
        print(f"   Error: {e}")
        return

    # Validate IDs are positive (TestRail IDs are always > 0)
    if project_id <= 0 or suite_id <= 0:
        print(f"\n⚠️  TestRail reporting disabled: Invalid ID values (must be > 0)")
        print(f"   TESTRAIL_PROJECT_ID={project_id}, TESTRAIL_SUITE_ID={suite_id}")
        return

    # Get project root directory (4 levels up from this file: reporters -> test_framework -> src -> project_root)
    project_root = Path(__file__).parent.parent.parent.parent.absolute()
    report_file = f"testrail-{project_id}-{suite_id}-report.json"
    report_path = project_root / report_file

    try:
        with open(report_path, 'w') as f:
            json.dump(_testrail_results, f, indent=2)
        print(f"\n{'='*70}")
        print(f"✅ TestRail Report Generated: {report_file}")
        print(f"📊 Total test cases: {len(_testrail_results)}")
        print(f"📁 File location: {report_path.absolute()}")
        print(f"{'='*70}\n")
    except Exception as e:
        print(f"❌ Error writing TestRail report: {e}")
        import traceback
        traceback.print_exc()
        raise

