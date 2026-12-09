"""
End-to-end tests: run main.py as a subprocess against each sample file,
the same way a user would from the command line or the upload path.
"""
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
MAIN = REPO / "main.py"
FIXTURES = Path(__file__).parent / "fixtures"

BANK_FIXTURES = {
  "wells_fargo": "wells_fargo.csv",
  "citibank": "citibank.csv",
  "usaa": "usaa.csv",
  "norm": "norm.tsv",
}


def run_cli(*args: str, cwd: Path) -> subprocess.CompletedProcess:
  return subprocess.run(
    [sys.executable, str(MAIN), *args],
    cwd=cwd,
    capture_output=True,
    text=True,
    encoding="utf-8",
    timeout=60,
  )


class CLITestCase(unittest.TestCase):
  def setUp(self) -> None:
    tmp = tempfile.TemporaryDirectory()
    self.addCleanup(tmp.cleanup)
    self.work = Path(tmp.name)
    self.out = self.work / "out"
    self.out.mkdir()

  def write_broken_copy(self, name: str, old: str, new: str) -> Path:
    text = (FIXTURES / name).read_text(encoding="utf-8")
    self.assertIn(old, text)
    target = self.work / name
    target.write_text(text.replace(old, new, 1), encoding="utf-8")
    return target


class CheckModeTests(CLITestCase):
  def test_check_passes_for_every_bank_fixture(self) -> None:
    for bank, name in BANK_FIXTURES.items():
      with self.subTest(bank=bank):
        result = run_cli(bank, str(FIXTURES / name), "--check", cwd=self.work)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("OK: 3 records parsed", result.stdout)

  def test_check_writes_no_output(self) -> None:
    result = run_cli("usaa", str(FIXTURES / "usaa.csv"), "--check", cwd=self.work)
    self.assertEqual(result.returncode, 0, result.stderr)
    self.assertFalse((self.work / "output").exists())

  def test_check_fails_when_a_row_is_skipped(self) -> None:
    target = self.write_broken_copy("citibank.csv", "64.18", "")
    result = run_cli("citibank", str(target), "--check", cwd=self.work)
    self.assertEqual(result.returncode, 1)
    self.assertIn("Skipped data row 3", result.stdout)
    self.assertIn("FAILED", result.stdout)

  def test_check_reports_format_error_without_traceback(self) -> None:
    target = self.write_broken_copy("usaa.csv", "Original Description", "Description")
    result = run_cli("usaa", str(target), "--check", cwd=self.work)
    self.assertEqual(result.returncode, 1)
    self.assertIn("Error: [usaa]", result.stderr)
    self.assertNotIn("Traceback", result.stderr)


class ConvertTests(CLITestCase):
  def test_convert_writes_output_for_every_bank(self) -> None:
    for bank, name in BANK_FIXTURES.items():
      with self.subTest(bank=bank):
        result = run_cli(bank, str(FIXTURES / name), "-o", str(self.out), cwd=self.work)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Parsed records     : 3", result.stdout)
        output = (self.out / "Normalized_Statement.txt").read_text(encoding="utf-8")
        # Header line plus one line per record.
        self.assertEqual(len(output.splitlines()), 4)
        (self.out / "Normalized_Statement.txt").unlink()

  def test_rerun_adds_nothing_new(self) -> None:
    first = run_cli("usaa", str(FIXTURES / "usaa.csv"), "-o", str(self.out), cwd=self.work)
    self.assertEqual(first.returncode, 0, first.stderr)
    second = run_cli("usaa", str(FIXTURES / "usaa.csv"), "-o", str(self.out), cwd=self.work)
    self.assertEqual(second.returncode, 0, second.stderr)
    self.assertEqual(self._count(second.stdout, "Added records"), 0)

  def test_failed_run_leaves_no_output(self) -> None:
    target = self.write_broken_copy("usaa.csv", "Amount", "Amt")
    result = run_cli("usaa", str(target), "-o", str(self.out), cwd=self.work)
    self.assertEqual(result.returncode, 1)
    self.assertIn("missing column(s) 'Amount'", result.stderr)
    self.assertNotIn("Traceback", result.stderr)
    self.assertFalse((self.out / "Normalized_Statement.txt").exists())

  def test_bad_date_reports_bank_and_row(self) -> None:
    target = self.write_broken_copy("wells_fargo.csv", "01/09/2026", "2026-01-09")
    result = run_cli("wells_fargo", str(target), "-o", str(self.out), cwd=self.work)
    self.assertEqual(result.returncode, 1)
    self.assertIn("[wells_fargo] data row 3:", result.stderr)

  def test_unknown_bank_exits_2(self) -> None:
    result = run_cli("nope", str(FIXTURES / "usaa.csv"), "--check", cwd=self.work)
    self.assertEqual(result.returncode, 2)
    self.assertIn("unknown bank 'nope'", result.stderr)

  def test_missing_input_file_exits_1(self) -> None:
    result = run_cli("usaa", str(self.work / "missing.csv"), "--check", cwd=self.work)
    self.assertEqual(result.returncode, 1)
    self.assertIn("Error:", result.stderr)
    self.assertNotIn("Traceback", result.stderr)

  @staticmethod
  def _count(stdout: str, label: str) -> int:
    match = re.search(rf"{label}\s*:\s*(\d+)", stdout)
    assert match, f"{label!r} not found in output"
    return int(match.group(1))


if __name__ == "__main__":
  unittest.main()
