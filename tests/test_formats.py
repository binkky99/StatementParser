"""
Per-bank format tests.

Each bank gets its sample fixture parsed directly by its parser, plus copies
of that fixture with one deliberate breakage (renamed column, bad date,
bad amount, blank amount) to confirm the parser fails with a FormatError
that names the bank and the data row.
"""
import tempfile
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

from banks import register_all
from normalizer.exceptions import FormatError
from normalizer.readers import DelimitedFileReader
from normalizer.registry import BankRegistry

FIXTURES = Path(__file__).parent / "fixtures"

register_all()


def parse_file(bank: str, path: Path):
  parser = BankRegistry.get(bank)()
  rows = DelimitedFileReader(path, parser.delimiter, parser.has_header).read()
  return parser.parse_rows(rows), parser


def corrupt(fixture: Path, out_dir: Path, line_index: int, old: str, new: str) -> Path:
  """Copy a fixture, replacing `old` with `new` on one line. line 0 is the header."""
  lines = fixture.read_text(encoding="utf-8").splitlines(keepends=True)
  assert old in lines[line_index], f"{old!r} not on line {line_index}"
  lines[line_index] = lines[line_index].replace(old, new, 1)
  target = out_dir / fixture.name
  target.write_text("".join(lines), encoding="utf-8")
  return target


class FormatTestMixin:
  """Shared checks. Concrete classes combine this with unittest.TestCase."""
  bank: str
  # Bank name stored on each record; differs from `bank` only for norm.
  record_bank: str | None = None
  fixture: str
  # Replacement on the header line that removes a required column.
  header_old: str
  header_new: str
  # Replacements on data row 3 (file line index 3). Each must appear on that line.
  date_old: str
  date_bad: str
  amount_old: str
  amount_bad: str

  expected_count = 3

  def setUp(self) -> None:
    self.tmp = tempfile.TemporaryDirectory()
    self.addCleanup(self.tmp.cleanup)
    self.out_dir = Path(self.tmp.name)
    self.fixture_path = FIXTURES / self.fixture

  def test_valid_fixture_parses(self) -> None:
    records, parser = parse_file(self.bank, self.fixture_path)
    self.assertEqual(len(records), self.expected_count)
    self.assertEqual(parser.skipped, [])
    for r in records:
      self.assertEqual(r.bank, self.record_bank or self.bank)
      self.assertIsInstance(r.transaction_date, date)
      self.assertIsInstance(r.amount, Decimal)
      self.assertEqual(len(r.key), 64)

  def test_renamed_column_fails_with_clear_error(self) -> None:
    path = corrupt(self.fixture_path, self.out_dir, 0, self.header_old, self.header_new)
    with self.assertRaises(FormatError) as ctx:
      parse_file(self.bank, path)
    self.assertIn(self.bank, str(ctx.exception))
    self.assertIn(repr(self.header_old.strip(",")), str(ctx.exception))
    self.assertEqual(ctx.exception.row, 1)

  def test_bad_date_fails_with_row_number(self) -> None:
    path = corrupt(self.fixture_path, self.out_dir, 3, self.date_old, self.date_bad)
    with self.assertRaises(FormatError) as ctx:
      parse_file(self.bank, path)
    self.assertEqual(ctx.exception.row, 3)
    self.assertIn(self.bank, str(ctx.exception))

  def test_bad_amount_fails_with_row_number(self) -> None:
    path = corrupt(self.fixture_path, self.out_dir, 3, self.amount_old, self.amount_bad)
    with self.assertRaises(FormatError) as ctx:
      parse_file(self.bank, path)
    self.assertEqual(ctx.exception.row, 3)
    self.assertIn(self.bank, str(ctx.exception))


class WellsFargoFormatTest(FormatTestMixin, unittest.TestCase):
  bank = "wells_fargo"
  fixture = "wells_fargo.csv"
  header_old = "DATE,"
  header_new = "POSTED DATE,"
  date_old = "01/09/2026"
  date_bad = "2026-01-09"
  amount_old = "-15.99"
  amount_bad = "fifteen"

  def test_first_record_values(self) -> None:
    records, _ = parse_file(self.bank, self.fixture_path)
    self.assertEqual(records[0].description, "SAFEWAY #1234")
    self.assertEqual(records[0].amount, Decimal("-42.10"))


class CitiBankFormatTest(FormatTestMixin, unittest.TestCase):
  bank = "citibank"
  fixture = "citibank.csv"
  header_old = "Member Name"
  header_new = "Cardholder"
  date_old = "01/12/2026"
  date_bad = "2026-01-12"
  amount_old = "64.18"
  amount_bad = "sixty"

  def test_first_record_values(self) -> None:
    records, _ = parse_file(self.bank, self.fixture_path)
    self.assertEqual(records[0].description, "SHELL OIL 5551")
    self.assertEqual(records[0].amount, Decimal("35.20"))
    self.assertEqual(records[0].member_name, "JANE DOE")

  def test_credit_column_is_used_when_debit_blank(self) -> None:
    records, _ = parse_file(self.bank, self.fixture_path)
    self.assertEqual(records[1].amount, Decimal("150.00"))

  def test_blank_amount_is_recorded_as_skipped(self) -> None:
    path = corrupt(self.fixture_path, self.out_dir, 3, "64.18", "")
    records, parser = parse_file(self.bank, path)
    self.assertEqual(len(records), 2)
    self.assertEqual(len(parser.skipped), 1)
    self.assertEqual(parser.skipped[0][0], 3)


class USAAFormatTest(FormatTestMixin, unittest.TestCase):
  bank = "usaa"
  fixture = "usaa.csv"
  header_old = "Original Description"
  header_new = "Description"
  date_old = "2026-01-15"
  date_bad = "01/15/2026"
  amount_old = "-88.00"
  amount_bad = "eighty"

  def test_first_record_values(self) -> None:
    records, _ = parse_file(self.bank, self.fixture_path)
    self.assertEqual(records[0].description, "CHIPOTLE 0123")
    self.assertEqual(records[0].transaction_date, date(2026, 1, 4))


class NormalizedFormatTest(FormatTestMixin, unittest.TestCase):
  bank = "norm"
  record_bank = "wells_fargo"  # the normalized file keeps the original bank name
  fixture = "norm.tsv"
  header_old = "amount"
  header_new = "amt"
  date_old = "2026-01-09"
  date_bad = "01/09/2026"
  amount_old = "-15.99"
  amount_bad = "fifteen"

  def test_header_line_is_the_column_list(self) -> None:
    # Row 3 of the fixture is one of the keys written by the normalizer.
    records, _ = parse_file(self.bank, self.fixture_path)
    self.assertEqual(records[2].key,
                     "97e21523363254e8b089f7ea467e85fbee0511369251a427cf4945da6e3c24ba")
    self.assertEqual(records[2].records[0].category, "Subscriptions")


if __name__ == "__main__":
  unittest.main()
