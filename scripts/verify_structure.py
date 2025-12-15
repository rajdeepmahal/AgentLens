#!/usr/bin/env python3
"""
Verify test framework structure is correct.

This script checks that duplicate test framework directories don't exist
in tests/ folder. All test framework code should be in src/test_framework/.
"""
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent
DUPLICATE_DIRS = [
    PROJECT_ROOT / "tests" / "fixtures",
    PROJECT_ROOT / "tests" / "hooks",
    PROJECT_ROOT / "tests" / "patches",
]

CORRECT_LOCATIONS = {
    "fixtures": PROJECT_ROOT / "src" / "test_framework" / "fixtures",
    "hooks": PROJECT_ROOT / "src" / "test_framework" / "hooks",
    "patches": PROJECT_ROOT / "src" / "test_framework" / "patches",
}


def main():
    """Check for duplicate directories and report issues."""
    errors = []
    warnings = []

    # Check for duplicate directories
    for dup_dir in DUPLICATE_DIRS:
        if dup_dir.exists():
            errors.append(
                f"❌ Found duplicate directory: {dup_dir}\n"
                f"   This should not exist! All test framework code is in src/test_framework/\n"
                f"   Delete it with: rm -rf {dup_dir}"
            )

    # Verify correct locations exist
    for name, correct_path in CORRECT_LOCATIONS.items():
        if not correct_path.exists():
            errors.append(
                f"❌ Missing correct directory: {correct_path}\n"
                f"   This should exist! It contains the test framework {name}."
            )

    # Report results
    if errors:
        print("=" * 80)
        print("STRUCTURE VERIFICATION FAILED")
        print("=" * 80)
        for error in errors:
            print(f"\n{error}")
        print("\n" + "=" * 80)
        return 1
    else:
        print("✅ Test framework structure is correct!")
        print("   All test framework code is in src/test_framework/")
        print("   No duplicate directories found in tests/")
        return 0


if __name__ == "__main__":
    sys.exit(main())


