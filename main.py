import argparse
import sys
from pathlib import Path
from banks import register_all
from normalizer.base import TransactionRecord
from normalizer.exceptions import StatementError
from normalizer.readers import CategoryMapReader, DelimitedFileReader
from normalizer.categorizer import Categorizer
from normalizer.registry import BankRegistry
from normalizer.writers import write_statement, write_unmapped
from normalizer.read_existing import load_existing_records

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
      description="Normalize bank statements into a standard CSV format"
    )

    parser.add_argument(
      "bank",
      help="Bank identifier (e.g. wells_fargo, citibank, usaa, norm)",
    )

    parser.add_argument(
      "input",
      type=Path,
      help="Input statement file (.csv or .tsv)",
    )

    parser.add_argument(
      "-o",
      "--output",
      type=Path,
      help="Output CSV path direcotry (default: ./output/normalized_statment.csv)",
    )

    parser.add_argument(
      "-c",
      "--categories",
      type=Path,
      help="Categories file that provides mapping from Description to Category",
    )

    parser.add_argument(
      "--credit",
      action='store_true',
      help="Categories file that provides mapping from Description to Category",
    )

    parser.add_argument(
      "--override",
      action='store_true',
      help="Override all categories regardless of if they are protected entries.",
    )

    parser.add_argument(
      "--check",
      action='store_true',
      help="Only verify that the file parses for the given bank. Writes nothing. "
           "Exits 0 if every row parses, 1 otherwise.",
    )

    return parser.parse_args()

def run(bank: str, path: Path, categoryPath: Path, credit: bool, existing_records: dict[str, TransactionRecord]):
  parser_cls = BankRegistry.get(bank)
  parser = parser_cls()
  parser.credit = credit

  rows = DelimitedFileReader(path, parser.delimiter, parser.has_header).read()
  if categoryPath is not None and categoryPath.exists():
    categoryRows = CategoryMapReader(categoryPath, '\t').read()
  else:
    categoryRows = dict()

  records = parser.parse_rows(rows)

  categorizer = Categorizer(categoryRows)
  unmapped = set()

  # post process of records.
  for r in records:
    for s in r.records:
      categorizer.apply(s, r.description, existing_records.get(r.key))

      if s.category is None:
        unmapped.add(r.description)

  return records, unmapped, parser.skipped

def merge_records(
    existing: dict[str, TransactionRecord],
    incoming: list[TransactionRecord],
) -> tuple[list[TransactionRecord], int, int, int]:
    added = 0
    updated = 0

    for record in incoming:
      old = existing.get(record.key)

      if old is None:
        existing[record.key] = record
        added += 1
      elif old != record and len(old.records) == 1:
        existing[record.key] = record
        updated += 1

    return list(existing.values()), added, updated

def check(args: argparse.Namespace) -> int:
  """Parse and categorize without reading or writing the output file."""
  parsed, unmapped, skipped = run(args.bank, args.input, args.categories, args.credit, {})

  for number, reason in skipped:
    print(f"Skipped data row {number}: {reason}")

  if skipped:
    print(f"FAILED: {len(skipped)} row(s) skipped; {len(parsed)} parsed. "
          f"The file format may have changed.")
    return 1

  print(f"OK: {len(parsed)} records parsed")
  if unmapped:
    print(f"Unmapped categories: {len(unmapped)}")
  return 0

def convert(args: argparse.Namespace) -> int:
  if args.output is not None:
    if not args.output.is_dir():
      print(f"Error: output path does not exist: {args.output}", file=sys.stderr)
      return 2
    output_dir = args.output
  else:
    output_dir = Path.cwd() / "output"
    output_dir.mkdir(parents=True, exist_ok=True)

  output_path = output_dir / "Normalized_Statement.txt"

  existing_records = load_existing_records(output_path)

  parsed_records, unmapped, skipped = run(args.bank, args.input, args.categories, args.credit, existing_records)
  merged, added, replaced = merge_records(existing_records, parsed_records)

  write_statement(output_path, merged)

  parsed_count = len(parsed_records)

  print(f"Parsed records     : {parsed_count}")
  print(f"Added records      : {added}")
  print(f"Updated records    : {replaced}")
  if skipped:
    print(f"Skipped rows       : {len(skipped)} (run with --check for details)")
  if unmapped:
    print(f"Unmapped categories: {len(unmapped)}")
  print(f"Output file        : {output_path}")

  if unmapped:
    output_unmapped = output_dir / "Unmapped_Categories.txt"
    print(f"Unmapped file      : {output_unmapped}")
    write_unmapped(output_dir / "Unmapped_Categories.txt", sorted(unmapped))
  return 0

def main() -> int:
  args = parse_args()
  register_all()

  if args.bank.lower() not in BankRegistry.all_keys():
    print(f"Error: unknown bank '{args.bank}'. "
          f"Choose from: {', '.join(sorted(BankRegistry.all_keys()))}", file=sys.stderr)
    return 2

  try:
    return check(args) if args.check else convert(args)
  except StatementError as exc:
    print(f"Error: {exc}", file=sys.stderr)
    return 1
  except UnicodeDecodeError as exc:
    print(f"Error: {args.input} is not UTF-8 text ({exc.reason})", file=sys.stderr)
    return 1
  except OSError as exc:
    print(f"Error: {exc}", file=sys.stderr)
    return 1

if __name__ == "__main__":
  sys.exit(main())
