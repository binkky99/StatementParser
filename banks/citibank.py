from datetime import datetime
from decimal import Decimal
from normalizer.base import BankStatementParser
from normalizer.registry import BankRegistry

class CitiBankParser(BankStatementParser):
  bank = "citibank"
  delimiter = ","
  has_header = True
  required_columns = ("Date", "Description", "Debit", "Credit", "Member Name")

  def parse_row(self, row):
    debit = (row["Debit"] or "").strip()
    credit = (row["Credit"] or "").strip()
    if debit:
      amount = Decimal(debit)        # non-numeric text raises InvalidOperation
    elif credit:
      amount = Decimal(credit)
    else:
      # Both columns are blank; base class records this as skipped.
      return None

    record = self._record(
      transaction_date=datetime.strptime(
        row["Date"], "%m/%d/%Y"
      ).date(),
      description=row["Description"],
      amount=amount,
      member_name=row["Member Name"],
      raw=row,
    )
    self.validate(record)
    return record

BankRegistry.register(CitiBankParser.bank, CitiBankParser)
