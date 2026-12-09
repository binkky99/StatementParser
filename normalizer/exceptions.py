class StatementError(Exception):
  pass

class ValidationError(StatementError):
  pass

class FormatError(StatementError):
  """
  A statement file does not match the format the bank parser expects.
  """
  def __init__(self, bank: str, message: str, row: int | None = None):
    self.bank = bank
    self.row = row
    location = f" data row {row}:" if row is not None else ""
    super().__init__(f"[{bank}]{location} {message}")
