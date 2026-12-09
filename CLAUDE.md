# CLAUDE.md

## Purpose

This tool reads bank statement exports (CSV/TSV) from multiple banks, normalizes each row into one common format, assigns a category to each transaction by matching its description against a mapping file, and merges the results into one cumulative tab-delimited file. The goal is to consolidate transactions from all accounts into a single file that can be opened in Excel or Google Sheets.

Each transaction gets a SHA-256 `key` so repeated runs can compare incoming records against what is already stored: new keys are added, and existing keys are updated unless they are protected.

## Layout

- `main.py`: CLI entry point. `run()` parses the input and applies categories. `merge_records()` merges incoming records into the existing set.
- `ui.py`: NiceGUI front end that reuses `run` and `merge_records` from `main.py`. Start with `python ui.py`, then open http://localhost:8080.
- `banks/`: one `BankStatementParser` subclass per bank (`wells_fargo.py`, `citibank.py`, `usaa.py`, `normalized.py`). Each parser self-registers through `BankRegistry.register`. `banks/__init__.py::register_all()` imports them.
- `normalizer/base.py`: `TransactionRecord`, `SubTransactionRecord`, the `BankStatementParser` base class, and `TransactionRecord.generate_key`.
- `normalizer/categorizer.py`: `CategoryRule` and `Categorizer` (regex matching).
- `normalizer/readers.py`: `CategoryMapReader` and `DelimitedFileReader`.
- `normalizer/writers.py`: `write_statement` and `write_unmapped`.
- `normalizer/read_existing.py`: `load_existing_records` reads the cumulative output file back in.
- `normalizer/exceptions.py`: `StatementError`, `ValidationError`, and `FormatError` (bank, data row, readable message).
- `tests/`: `unittest` suite. `test_formats.py` covers each bank parser. `test_cli.py` runs `main.py` against each fixture. Fixtures are in `tests/fixtures/` and are synthetic.
- `.claude/hooks/run_tests_before_commit.py`: Claude Code hook. Runs the test suite before a `git commit` made through Claude's Bash tool. Configured in `.claude/settings.json`.
- `.claude/hooks/block_commit_on_main.py`: Claude Code hook. Blocks a `git commit` made through Claude's Bash tool when it would land on `main` or `master`. Create a feature branch first.

## Pipeline

1. `DelimitedFileReader` reads the bank file.
2. `parser.parse_rows()` produces `TransactionRecord`s.
3. `Categorizer.apply()` sets each sub-record's category from the mapping file.
4. `merge_records()` merges the results into the existing records by `key`.
5. `write_statement()` writes the merged set to `output/Normalized_Statement.txt` (or `<-o dir>/Normalized_Statement.txt`).
6. Descriptions with no category are written to `Unmapped_Categories.txt` in the same directory.

## Invariants

Do not change these without a migration plan. Changing them invalidates keys already stored in the user's output file.

- **Key formula** (`normalizer/base.py:generate_key`): `sha256("bank|YYYY-MM-DD|description.lower()|abs(amount):.2f")`. The bank name is lowercased and stripped.
- Records that share a key within one statement are grouped into one `TransactionRecord` with multiple `SubTransactionRecord`s. Their amounts are summed.
- Because the key uses `abs(amount)`, a debit and a credit with the same amount, date and description share a key.
- `merge_records` replaces an existing record only when it has exactly one sub-record. This protects transactions that were manually split.
- `--credit` negates amounts in `BankStatementParser._record`.
- **Mapping file** (`-c`): tab-delimited with columns `regex`, `category`, `protect_manual`. Regexes are case-insensitive and matched against the description. The first matching regex wins. When `protect_manual` is `true` and the record already has a category, the existing category is kept.
- All input and output is UTF-8. Readers use `utf-8-sig` to strip a BOM. The output and the mapping file are tab-delimited.

## Adding a bank

1. Create `banks/<name>.py` with a `BankStatementParser` subclass. Set `bank`, `delimiter`, `has_header` and `required_columns` (the header names the parser needs). Implement `parse_row(row)` using `self._record(...)` and `self.validate(...)`. Return `None` to skip a row that has no usable amount.
2. Call `BankRegistry.register(<Parser>.bank, <Parser>)` at the bottom of the module.
3. Add the import to `banks/__init__.py::register_all()`.
4. Add a synthetic sample to `tests/fixtures/` and a `FormatTestMixin` subclass in `tests/test_formats.py`, plus an entry in `BANK_FIXTURES` in `tests/test_cli.py`.

`BankStatementParser.parse_rows` handles the loop, the missing-column check, and turning errors into `FormatError` with the data row number. Do not catch those errors inside `parse_row`.

The UI reads its bank list from the registry at runtime, so no UI change is needed. If the project fails to import, `ui.py` falls back to a hard-coded list.

## Running

```
python main.py <bank> <input.csv> -c <mapping.txt> -o <output_dir> [--credit]
python main.py <bank> <input.csv> --check [--credit]
```

- Banks: `wells_fargo`, `citibank`, `usaa`, `norm` (re-reading the normalized format).
- Without `-o`, output goes to `./output/`.
- `--check` parses the file and writes nothing. It exits 0 if every row parses, and 1 if the file has a format error or any row is skipped. Use it to see whether a bank's export format has changed.
- Format errors print one line to stderr, such as `Error: [usaa] data row 3: invalid value (...)`, and exit 1. Nothing is written, so the existing output file is left as it was.
- Exit codes: 0 success, 1 format or file error, 2 unknown bank or missing output directory.
- Python 3.10 or later is required (the code uses `dict | None`).
- Dependencies: `nicegui`, for the UI only. There is no requirements file. The tests need nothing beyond the standard library.

## Environment

- The user runs the tool on Windows, with data under `D:\data\statement-data\`. Development happens in WSL at `/mnt/d/workspace/StatementParser`.
- `ui.py` and `.vscode/launch.json` contain Windows paths on purpose. Do not convert them to POSIX paths without asking.

## Testing

```
python3 -m unittest discover -s tests -t .
```

Standard library only, no install needed. Run it from the repo root. Every bank has a synthetic sample in `tests/fixtures/`, and each test also breaks a copy of that sample (renamed column, bad date, bad amount) to confirm the error is reported with the bank and row.

A pre-commit hook runs this suite automatically before any `git commit` that Claude makes through its Bash tool. A failing suite blocks the commit. Commits typed in a terminal are not covered by the hook.

When a bank changes its format, add or replace the fixture with a sanitized sample from the new export, then run `--check` on it.

## Known issues

These are current behavior, not intended design. Do not treat them as the spec.

- `--override` is parsed in `main.py` but never used.
- The `--credit` help text is a copy of the `-c` help text.
- The `-o` help text says `Normalized_statment.csv`, but the actual output is `Normalized_Statement.txt`, which is tab-delimited.
- `CategoryRule.categories` is a list, but only `categories[0]` is used, so extra categories for the same regex are silently ignored.

## Conventions

- Keep changes minimal and match the style of the file you are editing. `main.py` and `normalizer/` use 2-space indentation, and `ui.py` uses 4.
- Do not commit unless asked. Do not commit `.claude/settings.local.json`.
