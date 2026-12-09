"""
Tests for .claude/hooks/block_commit_on_main.py.

Each case builds a throwaway git repo on a chosen branch and pipes a
Claude Code PreToolUse payload into the hook. Exit 2 means blocked.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
HOOK = REPO / ".claude" / "hooks" / "block_commit_on_main.py"


def make_repo(root: Path, branch: str) -> Path:
  """Create an empty git repo whose HEAD points at `branch`."""
  root.mkdir(parents=True, exist_ok=True)
  subprocess.run(["git", "init", "-q", str(root)], check=True)
  subprocess.run(
    ["git", "-C", str(root), "symbolic-ref", "HEAD", f"refs/heads/{branch}"],
    check=True,
  )
  return root


def run_hook(project_dir: Path, command: str) -> subprocess.CompletedProcess:
  payload = {"tool_name": "Bash", "tool_input": {"command": command}}
  env = {**os.environ, "CLAUDE_PROJECT_DIR": str(project_dir)}
  return subprocess.run(
    [sys.executable, str(HOOK)],
    input=json.dumps(payload),
    capture_output=True,
    text=True,
    env=env,
    timeout=30,
  )


class BlockCommitOnMainTests(unittest.TestCase):
  def setUp(self) -> None:
    tmp = tempfile.TemporaryDirectory()
    self.addCleanup(tmp.cleanup)
    self.base = Path(tmp.name)

  def repo(self, branch: str, name: str = "project") -> Path:
    return make_repo(self.base / name, branch)

  def test_blocks_commit_on_main(self) -> None:
    result = run_hook(self.repo("main"), "git commit -m 'x'")
    self.assertEqual(result.returncode, 2)
    self.assertIn("'main', which is protected", result.stderr)

  def test_blocks_commit_on_master(self) -> None:
    result = run_hook(self.repo("master"), "git commit -m 'x'")
    self.assertEqual(result.returncode, 2)

  def test_blocks_chained_commit_on_main(self) -> None:
    result = run_hook(self.repo("main"), "git add . && git commit -m 'x'")
    self.assertEqual(result.returncode, 2)

  def test_allows_commit_on_feature_branch(self) -> None:
    result = run_hook(self.repo("feature/x"), "git commit -m 'x'")
    self.assertEqual(result.returncode, 0, result.stderr)

  def test_allows_non_commit_commands_on_main(self) -> None:
    for command in ["git status", "git push origin main", "ls -la", "echo 'git commit'"]:
      with self.subTest(command=command):
        result = run_hook(self.repo("main"), command)
        self.assertEqual(result.returncode, 0, result.stderr)

  def test_allows_new_branch_created_before_commit(self) -> None:
    result = run_hook(self.repo("main"), "git checkout -b feature/y && git commit -m 'x'")
    self.assertEqual(result.returncode, 0, result.stderr)

  def test_blocks_switch_to_main_before_commit(self) -> None:
    result = run_hook(self.repo("feature/x"), "git switch main && git commit -m 'x'")
    self.assertEqual(result.returncode, 2)

  def test_checks_repo_named_by_git_dash_c(self) -> None:
    project = self.repo("feature/x", name="project")
    other_main = self.repo("main", name="other")
    result = run_hook(project, f"git -C {other_main} commit -m 'x'")
    self.assertEqual(result.returncode, 2)

    other_feature = self.repo("feature/z", name="other_feature")
    result = run_hook(project, f"git -C {other_feature} commit -m 'x'")
    self.assertEqual(result.returncode, 0, result.stderr)

  def test_ignores_malformed_payload(self) -> None:
    result = subprocess.run(
      [sys.executable, str(HOOK)],
      input="not json",
      capture_output=True,
      text=True,
      timeout=30,
    )
    self.assertEqual(result.returncode, 0)


if __name__ == "__main__":
  unittest.main()
