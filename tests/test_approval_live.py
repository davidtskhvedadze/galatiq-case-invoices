import os
import sqlite3

import pytest

from pipeline.graph import run
from pipeline.pay import pay
from pipeline.schema import Invoice, LineItem

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(not os.getenv("XAI_API_KEY"), reason="calls the real model, needs XAI_API_KEY"),
]

# Every sample invoice that passes validation and is under the limit. Each must be paid.
CLEAN = ["invoice_1001.txt", "invoice_1004.json", "invoice_1006.csv", "invoice_1011.pdf", "invoice_1012.pdf", "invoice_1015.csv"]


@pytest.fixture
def db(tmp_path):
    path = str(tmp_path / "inventory.db")
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE inventory (item TEXT PRIMARY KEY, stock INTEGER, unit_price REAL)")
    conn.execute("INSERT INTO inventory VALUES ('WidgetA', 15, 250.0), ('WidgetB', 10, 500.0), ('GadgetX', 5, 750.0)")
    conn.commit()
    conn.close()
    return path


@pytest.mark.parametrize("filename", CLEAN)
def test_real_models_do_not_hold_a_clean_invoice(filename, db):
    state = run(f"data/invoices/{filename}", db)
    assert state["flags"] == []
    assert state["status"] == "paid", state["decision"].reasoning


def test_a_vendor_that_was_paid_before_is_still_paid(db):
    earlier = Invoice(invoice_number="INV-0900", vendor="Summit Manufacturing Co.", total=1200.0, items=[LineItem(item="WidgetA", quantity=1)])
    assert pay(earlier, db).status == "paid"

    state = run("data/invoices/invoice_1011.pdf", db)
    assert "1 completed payment(s)" in state["proposal"].tool_results[0]
    assert state["status"] == "paid", state["decision"].reasoning
