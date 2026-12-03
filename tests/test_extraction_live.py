import os

import pytest

from pipeline.ingest import extract, load_text

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(not os.getenv("XAI_API_KEY"), reason="calls the real model, needs XAI_API_KEY"),
]

# file, vendor, items as (name, quantity, unit price), total, currency, due date
CASES = [
    ("invoice_1001.txt", "Widgets Inc.", [("WidgetA", 10, 250.0), ("WidgetB", 5, 500.0)], 5000.0, "USD", "2026-02-01"),
    ("invoice_1002.txt", "Gadgets Co.", [("GadgetX", 20, 750.0)], 15000.0, "USD", "2026-01-30"),
    ("invoice_1009.json", None, [("WidgetA", -5, 250.0), ("WidgetB", 2, 500.0)], -250.0, "USD", None),
    ("invoice_1012.pdf", "QuickShip Distributers", [("WidgetA", 12, 250.0), ("WidgetB", 7, 500.0), ("GadgetX", 4, 750.0)], 9975.0, "USD", "2026-02-25"),
    ("invoice_1003.txt", "Fraudster LLC", [("FakeItem", 100, 1000.0)], 100000.0, "USD", "yesterday"),
    ("invoice_1014.xml", "TechParts International", [("WidgetA", 4, 225.0), ("WidgetB", 6, 475.0)], 4125.0, "EUR", "2026-02-26"),
]


@pytest.mark.parametrize("filename, vendor, items, total, currency, due_date", CASES)
def test_extraction(filename, vendor, items, total, currency, due_date):
    invoice = extract(load_text(f"data/invoices/{filename}"))

    assert (invoice.vendor or None) == vendor
    assert [(i.item.replace(" ", ""), i.quantity, i.unit_price) for i in invoice.items] == items
    assert invoice.total == total
    assert invoice.currency == currency
    assert invoice.due_date == due_date

def test_reads_an_invoice_number_under_an_unusual_label():  # "INV NO:    INV 1012"
    invoice = extract(load_text("data/invoices/invoice_1012.txt"))
    assert invoice.invoice_number is not None and "1012" in invoice.invoice_number