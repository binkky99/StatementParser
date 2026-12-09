#!/usr/bin/env python3
"""
Claude Code PreToolUse hook for the Bash tool.

If the command about to run is a `git commit`, run the test suite first.
A failing suite exits with code 2, which blocks the commit and sends the
test output back to Claude. Every other command passes through untouched.
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

PROJECT_DIR = Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path(__file__).resolve().parents[2])

# Matches `git commit` at the start of a command or after ; & | ( ,
# allowing global options such as `git -C <dir> commit` or `git -c k=v commit`.
COMMIT_PATTERN = re.compile(
  r"(^|[;&|(]\s*)git\s+(?:(?:-C|-c)\s+\S+\s+)*commit\b"
)

TEST_COMMAND = [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-t", "."]


def main() -> int:
  try:
    payload = json.load(sys.stdin)
  except json.JSONDecodeError:
    return 0

  if payload.get("tool_name", "Bash") != "Bash":
    return 0

  command = (payload.get("tool_input") or {}).get("command", "")
  if not COMMIT_PATTERN.search(command):
    return 0

  result = subprocess.run(
    TEST_COMMAND,
    cwd=PROJECT_DIR,
    capture_output=True,
    text=True,
    timeout=600,
  )
  if result.returncode == 0:
    return 0

  output = (result.stdout + result.stderr).strip()
  print(
    "Commit blocked: the test suite failed. Fix the tests, then commit again.\n\n"
    + output,
    file=sys.stderr,
  )
  return 2


if __name__ == "__main__":
  sys.exit(main())
