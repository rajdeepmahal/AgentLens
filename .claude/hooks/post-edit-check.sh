#!/bin/bash
# Claude Code post-edit hook
# Runs after every Edit/Write tool call.
# Receives JSON on stdin with the tool parameters.
# Stdout is fed back to Claude as context.

set -euo pipefail

cd /Users/rajdeepmahal/Desktop/AgentLens

# Extract file_path from the JSON input
FILE_PATH=$(python3 -c "
import sys, json
try:
    d = json.load(sys.stdin)
    print(d.get('file_path', ''))
except:
    print('')
" 2>/dev/null)

if [ -z "$FILE_PATH" ] || [ ! -f "$FILE_PATH" ]; then
  exit 0
fi

case "$FILE_PATH" in
  *.py)
    # Fast per-file Python syntax check
    if ! python3 -m py_compile "$FILE_PATH" 2>&1; then
      echo "HOOK FAIL: Python syntax error in $(basename "$FILE_PATH")"
      exit 1
    fi
    ;;
  *.tsx|*.ts)
    # For TypeScript, only flag if tsc is already known to be broken.
    # Full tsc is too slow for every edit (~3-5s). Instead, do a quick
    # check for common issues: missing dark: pairs in className strings.
    if grep -n 'className=' "$FILE_PATH" | grep -E 'bg-white|bg-surface-50|text-surface-900|border-surface-200' | grep -v 'dark:' > /dev/null 2>&1; then
      LINES=$(grep -n 'className=' "$FILE_PATH" | grep -E 'bg-white|bg-surface-50|text-surface-900|border-surface-200' | grep -v 'dark:')
      echo "HOOK WARN: Possible missing dark: variants in $(basename "$FILE_PATH"):"
      echo "$LINES" | head -5
    fi
    ;;
esac
