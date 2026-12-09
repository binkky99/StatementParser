from datetime import datetime
from decimal import Decimal
from normalizer.base import BankStatementParser
from normalizer.registry import BankRegistry

class WellsFargoParser(BankStatementParser):
  bank = "wells_fargo"

  delimiter = ","
  has_header = True
  required_columns = ("DATE", "AMOUNT", "DESCRIPTION")

  def parse_row(self, row):
    record = self._record(
      transaction_date=datetime.strptime(
        row["DATE"], "%m/%d/%Y"
      ).date(),
      description=row["DESCRIPTION"],
      amount=Decimal(row["AMOUNT"]),
      raw=row,
    )
    self.validate(record)
    return record

BankRegistry.register(WellsFargoParser.bank, WellsFargoParser)
