from datetime import datetime
from decimal import Decimal
from normalizer.base import BankStatementParser, PARSE_ERRORS, SubTransactionRecord
from normalizer.exceptions import FormatError
from normalizer.registry import BankRegistry

class NormalizedParser(BankStatementParser):
  bank = "norm"

  delimiter = "\t"
  has_header = True
  # Columns written by normalizer/writers.py::write_statement.
  required_columns = (
    "bank", "transaction_date", "description", "amount",
    "category", "member_name", "key",
  )

  def parse_rows(self, rows):
    self.skipped = []
    records_by_ref: dict[str, list[dict]] = {}

    # Group rows by key. A normalized file can hold several rows for one key
    # (split transactions), so their amounts are summed below.
    for number, row in enumerate(rows, start=1):
      try:
        self._ensure_columns(row, number)
        datetime.strptime(row["transaction_date"], "%Y-%m-%d")
        Decimal(row["amount"])
      except FormatError:
        raise
      except PARSE_ERRORS as exc:
        raise self.format_error(exc, number) from exc
      records_by_ref.setdefault(row["key"], []).append(row)

    records = []
    for value in records_by_ref.values():
      first = value[0]
      amount = sum(Decimal(entry["amount"]) for entry in value)

      record = self._record(
        transaction_date=datetime.strptime(
          first["transaction_date"], "%Y-%m-%d"
        ).date(),
        description=first["description"],
        amount=amount,
        bank=first["bank"],
        key=first["key"],
        member_name=first["member_name"],
        records=[SubTransactionRecord(Decimal(entry["amount"]), entry["category"], entry) for entry in value],
        raw=first,
      )
      self.validate(record)
      records.append(record)

    return records

BankRegistry.register(NormalizedParser.bank, NormalizedParser)
