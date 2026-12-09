from datetime import datetime
from decimal import Decimal
from normalizer.base import BankStatementParser
from normalizer.registry import BankRegistry

class USAAParser(BankStatementParser):
  bank = "usaa"
  delimiter = ","
  has_header = True
  required_columns = ("Date", "Amount", "Original Description")

  def parse_row(self, row):
    record = self._record(
      transaction_date=datetime.strptime(
        row["Date"], "%Y-%m-%d"
      ).date(),
      description=row["Original Description"],
      amount=Decimal(row["Amount"]),
      raw=row,
    )
    self.validate(record)
    return record

BankRegistry.register(USAAParser.bank, USAAParser)
