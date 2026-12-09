from pathlib import Path
from .base import TransactionRecord
from banks.normalized import NormalizedParser
from .readers import DelimitedFileReader

def load_existing_records(path: Path) -> dict[str, TransactionRecord]:
    if not path.exists():
        return {}

    parser = NormalizedParser()
    reader = DelimitedFileReader(path, parser.delimiter, has_header=True)
    rows = reader.read()

    records = parser.parse_rows([
        row for row in rows
        if any(str(value).strip() for value in row.values())
    ])
    return {r.key: r for r in records}