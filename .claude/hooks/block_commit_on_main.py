#!/usr/bin/env python3
"""
Claude Code PreToolUse hook for the Bash tool.

Blocks `git commit` when it would land on a protected branch (main or master).
Exit code 2 blocks the command and returns the message to Claude. Everything
else passes through untouched.

The branch is the one the commit will be made on:
  - if the command switches branches before committing (`git checkout -b x && git commit`),
    the last switch target is used;
  - otherwise the branch currently checked out in the target repo is used.
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

PROJECT_DIR = Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path(__file__).resolve().parents[2])
PROTECTED_BRANCHES = {"main", "master"}

GLOBAL_OPTS = r"(?:(?:-C|-c)\s+\S+\s+)*"
COMMIT = re.compile(rf"(^|[;&|(]\s*)git\s+{GLOBAL_OPTS}commit\b")
TARGET_DIR = re.compile(r"\bgit\s+-C\s+(\S+)")
SWITCH = re.compile(
  rf"\bgit\s+{GLOBAL_OPTS}(?:checkout|switch)\s+(?:-[bBcC]\s+)?(?:-\S*\s+)*(\S+)"
)


def current_branch(repo_dir: Path) -> str | None:
  result = subprocess.run(
    # symbolic-ref works on a branch with no commits yet; rev-parse does not.
    ["git", "-C", str(repo_dir), "symbolic-ref", "--short", "-q", "HEAD"],
    capture_output=True,
    text=True,
  )
  if result.returncode != 0:
    return None
  return result.stdout.strip()


def commit_branch(command: str) -> str | None:
  switches = list(SWITCH.finditer(command))
  if switches:
    return switches[-1].group(1).strip("'\"")

  dir_match = TARGET_DIR.search(command)
  repo_dir = PROJECT_DIR
  if dir_match:
    repo_dir = (PROJECT_DIR / dir_match.group(1).strip("'\"")).resolve()
  return current_branch(repo_dir)


def main() -> int:
  try:
    payload = json.load(sys.stdin)
  except json.JSONDecodeError:
    return 0

  if payload.get("tool_name", "Bash") != "Bash":
    return 0

  command = (payload.get("tool_input") or {}).get("command", "")
  if not COMMIT.search(command):
    return 0

  branch = commit_branch(command)
  if branch not in PROTECTED_BRANCHES:
    return 0

  print(
    f"Commit blocked: this commit would land on '{branch}', which is protected. "
    "Create a feature branch first (git switch -c <name>), then commit there.",
    file=sys.stderr,
  )
  return 2


if __name__ == "__main__":
  sys.exit(main())
