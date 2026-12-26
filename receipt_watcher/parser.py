"""Turn receipt text into a date, merchant and total. Pure functions, no I/O."""

import re
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from .exceptions import ParseError


@dataclass(frozen=True)
class Receipt:
    date: date
    merchant: str
    amount: Decimal


MONTHS = {m: i for i, m in enumerate(
    "jan feb mar apr may jun jul aug sep oct nov dec".split(), start=1)}
_MONTH = (r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)"
          r"(?:uary|ruary|ch|il|e|y|ust|t|tember|ober|ember)?")

ISO_DATE = re.compile(r"(?<!\d)(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})(?!\d)")
NUMERIC_DATE = re.compile(r"(?<![\d.])(\d{1,2})([-/.])(\d{1,2})\2(\d{4}|\d{2})(?![\d.])")
DAY_MONTH = re.compile(
    rf"(?<!\d)(\d{{1,2}})(?:st|nd|rd|th)?[\s-]+({_MONTH})\b\.?,?[\s-]+(\d{{4}}|\d{{2}})(?!\d)",
    re.IGNORECASE)
MONTH_DAY = re.compile(
    rf"\b({_MONTH})\b\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?,?\s+(\d{{4}})(?!\d)",
    re.IGNORECASE)

# 1,234.56  |  1234.5  |  1.234,56  |  12,50  |  1,250
MONEY = re.compile(
    r"(?<![\d.,])("
    r"\d{1,3}(?:,\d{2,3})*,\d{3}(?:\.\d{1,2})?"
    r"|\d{1,3}(?:\.\d{3})+,\d{2}"
    r"|\d+(?:[.,]\d{1,2})?"
    r")(?![\d]|[.,]\d|\s*%)")

# Highest priority first.
TOTAL_PATTERNS = [
    re.compile(p, re.IGNORECASE) for p in (
        r"\bgrand\s*total\b",
        r"\b(?:total|amount|balance)\s*(?:due|payable|paid)\b|\bnet\s*(?:total|payable|amount)\b",
        r"\btotal\b",
    )
]
NOT_A_TOTAL = re.compile(
    r"sub[\s-]*total|total\s*(?:items?|qty|quantity|savings?|discount|tax|vat|gst)\b"
    r"|(?:tax|vat|gst|discount|savings)\s*total", re.IGNORECASE)

GENERIC_LINE = re.compile(
    r"^\W*(?:(?:tax|sales|cash)\s+)?(?:receipt|invoice|bill|welcome(?:\s+to)?|thank\s*you.*|"
    r"(?:customer|merchant|duplicate)\s+copy|original)\W*$", re.IGNORECASE)
NOT_A_MERCHANT = re.compile(
    r"\b(?:date|time|tel|phone|ph|fax|ntn|strn|gstin?|vat|invoice\s*(?:no|#)|receipt\s*(?:no|#)|"
    r"total|cashier|order\s*(?:no|#))\b|@|www\.|https?:", re.IGNORECASE)


def parse_receipt(text: str, date_order: str = "DMY", today: date | None = None) -> Receipt:
    """Extract all three fields, or raise ParseError naming what is missing."""
    found = {
        "date": parse_date(text, date_order, today),
        "merchant": parse_merchant(text),
        "amount": parse_total(text),
    }
    missing = [name for name, value in found.items() if value is None]
    if missing:
        raise ParseError(f"Could not find: {', '.join(missing)}")
    return Receipt(**found)


def parse_date(text: str, date_order: str = "DMY", today: date | None = None) -> date | None:
    """Return the first plausible date, preferring lines that say 'date'."""
    latest = (today or date.today()) + timedelta(days=1)
    lines = sorted(text.splitlines(), key=lambda line: not re.search(
        r"(?<!due )(?<!exp )\bdate\b", line, re.IGNORECASE))
    for line in lines:
        if re.search(r"\b(?:due date|expiry|expires?|valid until|return by)\b", line, re.IGNORECASE):
            continue
        for candidate in _dates_in(line, date_order):
            if date(2000, 1, 1) <= candidate <= latest:
                return candidate
    return None


def _dates_in(line: str, date_order: str):
    parts = []
    parts += [(y, m, d) for y, m, d in ISO_DATE.findall(line)]
    for first, _, second, year in NUMERIC_DATE.findall(line):
        day, month = (first, second) if date_order.upper() == "DMY" else (second, first)
        if int(month) > 12:  # unambiguous the other way round
            day, month = month, day
        parts.append((year, month, day))
    parts += [(y, MONTHS[m[:3].lower()], d) for d, m, y in DAY_MONTH.findall(line)]
    parts += [(y, MONTHS[m[:3].lower()], d) for m, d, y in MONTH_DAY.findall(line)]

    for year, month, day in parts:
        year = int(year)
        try:
            yield date(year + 2000 if year < 100 else year, int(month), int(day))
        except ValueError:
            continue


def parse_merchant(text: str) -> str | None:
    """Return the first header line that looks like a business name."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    for line in lines[:8]:
        if GENERIC_LINE.match(line) or NOT_A_MERCHANT.search(line):
            continue
        if any(True for _ in _dates_in(line, "DMY")):
            continue
        letters = sum(c.isalpha() for c in line)
        if letters < 3 or letters < len(line.replace(" ", "")) * 0.5:
            continue
        return " ".join(line.split()).strip(" *-=_|#.:,")
    return None


def parse_total(text: str) -> Decimal | None:
    """Return the amount beside the strongest 'total' label.

    Deliberately no 'largest number' fallback: a wrong expense is worse than
    a file waiting in the failed folder.
    """
    lines = [line for line in text.splitlines() if line.strip()]
    for pattern in TOTAL_PATTERNS:
        # Bottom-up: the final total is usually the last one printed.
        for index in range(len(lines) - 1, -1, -1):
            match = pattern.search(lines[index])
            if not match or NOT_A_TOTAL.search(lines[index]):
                continue
            amounts = MONEY.findall(lines[index][match.end():])
            if not amounts and index + 1 < len(lines):
                following = lines[index + 1].strip()
                # Only accept a next line that holds nothing but an amount.
                if re.fullmatch(r"(?:rs\.?|pkr|usd|eur|gbp|[$€£₹])?\s*[\d.,]+", following, re.IGNORECASE):
                    amounts = MONEY.findall(following)
            if amounts:
                value = _to_decimal(amounts[-1])
                if value > 0:
                    return value
    return None


def _to_decimal(raw: str) -> Decimal:
    if re.search(r",\d{1,2}$", raw):  # comma used as decimal mark
        raw = raw.replace(".", "").replace(",", ".")
    else:
        raw = raw.replace(",", "")
    return Decimal(raw).quantize(Decimal("0.01"))
