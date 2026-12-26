"""Errors that send a receipt to the failed folder."""


class ReceiptError(Exception):
    """Base class for expected, per-file failures."""


class UnreadableFileError(ReceiptError):
    """The file is corrupt, encrypted, empty, unsupported or has no readable text."""


class ParseError(ReceiptError):
    """Text was read, but a required field could not be found."""
