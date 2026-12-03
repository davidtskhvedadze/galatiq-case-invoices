import sqlite3

import pytest

from pipeline.schema import Invoice, LineItem
from pipeline.validate import normalize_item, validate


@pytest.fixture
def db(tmp_path):
    path = str(tmp_path / "inventory.db")
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE inventory (item TEXT PRIMARY KEY, stock INTEGER, unit_price REAL)")
    conn.execute(
        "INSERT INTO inventory VALUES ('WidgetA', 15, 250.0), ('WidgetB', 10, 500.0), ('GadgetX', 5, 750.0), ('FakeItem', 0, NULL)"
    )
    conn.commit()
    conn.close()
    return path


def invoice(items, total, **fields):
    defaults = {"invoice_number": "INV-1", "vendor": "Test Co.", "due_date": "2026-02-01"}
    return Invoice(items=[LineItem(item=i, quantity=q, unit_price=p) for i, q, p in items], total=total, **{**defaults, **fields})


def codes(flags):
    return sorted({f.code for f in flags})


def test_clean_invoice_has_no_flags(db):  # INV-1001
    assert validate(invoice([("WidgetA", 10, 250.0), ("WidgetB", 5, 500.0)], 5000.0), db) == []


def test_quantity_over_stock(db):  # INV-1002
    assert codes(validate(invoice([("GadgetX", 20, 750.0)], 15000.0), db)) == ["EXCEEDS_STOCK"]


def test_zero_stock_item_and_bad_date(db):  # INV-1003
    flags = validate(invoice([("FakeItem", 100, 1000.0)], 100000.0, due_date="yesterday"), db)
    assert codes(flags) == ["EXCEEDS_STOCK", "INVALID_DUE_DATE"]


def test_unknown_item(db):  # INV-1016
    assert codes(validate(invoice([("WidgetC", 3, 350.0)], 1050.0), db)) == ["UNKNOWN_ITEM"]


def test_negative_quantity_and_missing_fields(db):  # INV-1009
    flags = validate(invoice([("WidgetA", -5, 250.0), ("WidgetB", 2, 500.0)], -250.0, vendor="", due_date=None, subtotal=1000.0), db)
    assert codes(flags) == ["INVALID_QUANTITY", "MISSING_DUE_DATE", "MISSING_VENDOR", "NON_POSITIVE_TOTAL", "SUBTOTAL_MISMATCH"]


def test_total_that_does_not_add_up(db):  # INV-1007: 14,750 + 885 is 15,635, not 15,525
    flags = validate(invoice([("WidgetA", 5, 250.0)], 15525.0, subtotal=1250.0, tax=885.0), db)
    assert "TOTAL_MISMATCH" in codes(flags)


def test_stock_is_summed_across_lines(db):  # INV-1013: 15 + 5 + 2 WidgetA against 15 in stock
    flags = validate(invoice([("WidgetA", 15, 250.0), ("WidgetA", 5, 250.0), ("WidgetA", 2, 250.0)], 5500.0), db)
    assert codes(flags) == ["EXCEEDS_STOCK"]


def test_price_different_from_list(db):  # INV-1010 rush order at 300
    assert codes(validate(invoice([("WidgetA (rush order)", 4, 300.0)], 1200.0), db)) == ["PRICE_MISMATCH"]


def test_scan_typo_in_item_name_still_matches(db):  # INV-1012 "Widget A"
    assert validate(invoice([("Widget A", 12, 250.0)], 3000.0), db) == []


def test_foreign_currency(db):  # INV-1014
    flags = validate(invoice([("WidgetA", 4, 250.0)], 1000.0, currency="EUR"), db)
    assert codes(flags) == ["UNSUPPORTED_CURRENCY"]


def test_item_name_cannot_inject_sql(db):
    flags = validate(invoice([("x' OR '1'='1", 1, 1.0)], 1.0), db)
    assert codes(flags) == ["UNKNOWN_ITEM"]


def test_normalize_item():
    assert normalize_item("Widget A") == "widgeta"
    assert normalize_item("WidgetA (rush order)") == "widgeta"