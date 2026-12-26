from datetime import date
from decimal import Decimal

import pytest

from receipt_watcher.exceptions import ParseError
from receipt_watcher.parser import parse_date, parse_merchant, parse_receipt, parse_total
from tests.conftest import SAMPLE

TODAY = date(2026, 12, 31)


def test_full_receipt():
    receipt = parse_receipt(SAMPLE, today=TODAY)
    assert receipt.date == date(2026, 3, 14)
    assert receipt.merchant == "FreshMart Superstore"
    assert receipt.amount == Decimal("5.78")


@pytest.mark.parametrize("text", [
    "2026-03-04", "04/03/2026", "04-03-26", "4 March 2026",
    "04-Mar-2026", "Mar 4, 2026", "March 4th 2026",
])
def test_date_formats(text):
    assert parse_date(text, today=TODAY) == date(2026, 3, 4)


def test_month_first_order():
    assert parse_date("03/04/2026", "MDY", TODAY) == date(2026, 3, 4)


@pytest.mark.parametrize("text", ["31/02/2026", "01/01/2099", "no date here"])
def test_rejects_bad_dates(text):
    assert parse_date(text, today=TODAY) is None


def test_skips_due_date():
    text = "Due Date: 01/05/2026\nIssued 02/04/2026"
    assert parse_date(text, today=TODAY) == date(2026, 4, 2)


@pytest.mark.parametrize("text,expected", [
    ("TOTAL 12.50", "12.50"),
    ("Total: $1,234.56", "1234.56"),
    ("Grand Total Rs. 2,450", "2450.00"),
    ("Total PKR 1,23,456.00", "123456.00"),
    ("TOTAL 1.234,56 EUR", "1234.56"),
    ("Amount Due\n$45.00", "45.00"),
    ("Total 90.00\nGrand Total 99.00\nCash Total 100.00", "99.00"),
    ("Subtotal 10.00\nTotal Tax 1.00\nTotal 11.00\nTotal Items 3", "11.00"),
])
def test_totals(text, expected):
    assert parse_total(text) == Decimal(expected)


@pytest.mark.parametrize("text", ["Subtotal 10.00", "Milk 3.00", "TOTAL", "Total 0.00"])
def test_no_guessing_total(text):
    assert parse_total(text) is None


def test_merchant_skips_headings():
    text = "*** TAX INVOICE ***\nTel: 021-1234567\nJoe's Diner\n"
    assert parse_merchant(text) == "Joe's Diner"


def test_error_names_missing_fields():
    with pytest.raises(ParseError, match="date, amount"):
        parse_receipt("Some Shop\nhello")
