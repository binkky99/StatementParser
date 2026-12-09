from abc import abstractmethod
import hashlib
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Iterable, Optional
from .exceptions import FormatError, ValidationError

# Exceptions raised by a malformed row, which parse_rows reports as FormatError.
PARSE_ERRORS = (KeyError, ValueError, InvalidOperation, ValidationError)

@dataclass
class TransactionRecord:
  bank: str
  transaction_date: date
  amount: Decimal
  description: str
  member_name: Optional[str] = None
  records: list[SubTransactionRecord] = field(default_factory=list)
  raw: dict | None = field(default=None, compare=False)
  key: str = field(default=None)

  def __post_init__(self) -> None:
    if isinstance(self.member_name, str) and self.member_name.strip() == "":
        self.member_name = None
    if self.key is None:
      self.key = self.generate_key(
          self.bank, self.transaction_date, self.description, self.amount
      )

  @staticmethod
  def generate_key(bank: str, transaction_date: date, description: str, amount: Decimal) -> str:
      """
      Deterministic, stable record key.
      """
      payload = "|".join([
        bank.lower().strip(),
        transaction_date.isoformat(),
        description.lower(),
        f"{abs(amount):.2f}",
      ])

      return hashlib.sha256(payload.encode("utf-8")).hexdigest()

@dataclass
class SubTransactionRecord:
  amount: Decimal
  category: Optional[str] = None
  raw: dict | None = field(default=None, compare=False)

  def __post_init__(self) -> None:
    if isinstance(self.category, str) and self.category.strip() == "":
        self.category = None


class BankStatementParser:
  """
  Base class each bank must implement.

  Subclasses declare `required_columns` and implement `parse_row`, which
  returns a TransactionRecord, or None to skip the row. `parse_rows` wraps
  per-row errors in FormatError so callers get the bank and row number.
  """
  bank: str | None = None

  credit: bool = False
  delimiter: str = ","
  has_header: bool = True
  required_columns: tuple[str, ...] = ()

  def __init__(self) -> None:
    # (data row number, reason) for every row that was skipped on the last parse.
    self.skipped: list[tuple[int, str]] = []

  @abstractmethod
  def parse_row(self, row: dict | list[str]) -> TransactionRecord | None:
    raise NotImplementedError

  def parse_rows(self, rows: Iterable[dict | list[str]]) -> list[TransactionRecord]:
    self.skipped = []
    records: list[TransactionRecord] = []

    for number, row in enumerate(rows, start=1):
      try:
        self._ensure_columns(row, number)
        record = self.parse_row(row)
      except FormatError:
        raise
      except PARSE_ERRORS as exc:
        raise self.format_error(exc, number) from exc

      if record is None:
        self.skipped.append((number, "row has no usable amount"))
      else:
        records.append(record)

    return records

  def format_error(self, exc: Exception, row: int | None) -> FormatError:
    """Translate a low-level parse exception into a FormatError for this bank."""
    if isinstance(exc, KeyError):
      return FormatError(self.bank, f"missing column {exc}", row=row)
    if isinstance(exc, ValidationError):
      return FormatError(self.bank, str(exc), row=row)
    if isinstance(exc, InvalidOperation):
      return FormatError(self.bank, "invalid amount", row=row)
    return FormatError(self.bank, f"invalid value ({exc})", row=row)

  def _ensure_columns(self, row: dict | list[str], number: int) -> None:
    if not self.required_columns or not isinstance(row, dict):
      return
    missing = [c for c in self.required_columns if c not in row]
    if missing:
      found = ", ".join(repr(k) for k in row)
      expected = ", ".join(repr(m) for m in missing)
      raise FormatError(
        self.bank,
        f"missing column(s) {expected}; found columns: {found}",
        row=number,
      )

  def _record(
      self,
      *,
      transaction_date: date,
      description: str,
      amount: Decimal | None = None,
      bank: str | None = None,
      member_name: str | None = None,
      records: list[SubTransactionRecord] = None,
      raw: dict | None = None,
      key: str | None = None
  ) -> TransactionRecord:
    amount=amount if not self.credit else amount * -1
    if records is None:
      records = [SubTransactionRecord(amount)]

    return TransactionRecord(
      bank=bank if bank is not None else self.bank,
      transaction_date=transaction_date,
      description=description,
      amount=amount,
      member_name=member_name,
      records=records,
      raw=raw,
      key=key
    )

  def validate(self, record: TransactionRecord) -> None:
    if not isinstance(record.transaction_date, date):
      raise ValidationError("Invalid date")
    if not isinstance(record.amount, Decimal):
      raise ValidationError("Invalid amount")