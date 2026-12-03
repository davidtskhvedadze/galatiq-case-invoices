import sqlite3
from unittest.mock import patch

import pytest

from pipeline.pay import check_duplicate, clear_payments, pay, vendor_history
from pipeline.schema import Invoice, LineItem


@pytest.fixture
def db(tmp_path):
    return str(tmp_path / "test.db")


def invoice(number="INV-1004", total=1890.0, vendor="Precision Parts Ltd."):
    return Invoice(invoice_number=number, vendor=vendor, total=total, items=[LineItem(item="WidgetA", quantity=3)])


def stored_status(db, key):
    conn = sqlite3.connect(db)
    row = conn.execute("SELECT status FROM payments WHERE invoice_number = ?", (key,)).fetchone()
    conn.close()
    return row[0]


def test_first_payment_succeeds(db):
    result = pay(invoice(), db)
    assert result.status == "paid"
    assert stored_status(db, "INV-1004") == "paid"


def test_same_invoice_five_times_is_paid_once(db):
    with patch("pipeline.pay.mock_payment", return_value={"status": "success"}) as bank:
        statuses = [pay(invoice(), db).status for _ in range(5)]
    assert statuses == ["paid", "duplicate", "duplicate", "duplicate", "duplicate"]
    assert bank.call_count == 1


def test_differently_written_numbers_are_the_same_invoice(db):
    assert pay(invoice(number="INV 1012"), db).status == "paid"
    assert pay(invoice(number="INV-1012"), db).status == "duplicate"


def test_bank_refusal_is_recorded_as_failed(db):
    with patch("pipeline.pay.mock_payment", return_value={"status": "error"}):
        assert pay(invoice(), db).status == "failed"
    assert stored_status(db, "INV-1004") == "failed"


def test_bank_crash_is_recorded_as_failed_and_blocks_a_blind_retry(db):
    with patch("pipeline.pay.mock_payment", side_effect=ConnectionError("bank is down")):
        assert pay(invoice(), db).status == "failed"
    assert pay(invoice(), db).status == "duplicate"


def test_pay_refuses_an_invoice_it_cannot_identify(db):
    with pytest.raises(ValueError):
        pay(invoice(number=None), db)


def test_no_flag_for_a_new_invoice(db):
    assert check_duplicate(invoice(), db) == []


def test_same_number_and_amount_is_a_duplicate(db):
    pay(invoice(), db)
    assert [f.code for f in check_duplicate(invoice(), db)] == ["DUPLICATE_INVOICE"]


def test_same_number_with_a_new_amount_is_a_revision(db):  # invoice_1004_revised.json
    pay(invoice(total=1890.0), db)
    assert [f.code for f in check_duplicate(invoice(total=5940.0), db)] == ["REVISED_INVOICE"]

def test_vendor_with_no_payments_has_no_history(db):
    assert vendor_history("Precision Parts Ltd.", db) == "No completed payments to 'Precision Parts Ltd.' on record."


def test_vendor_history_counts_only_completed_payments(db):
    pay(invoice(number="INV-1", total=1000.0), db)
    pay(invoice(number="INV-2", total=500.0), db)
    with patch("pipeline.pay.mock_payment", return_value={"status": "error"}):
        pay(invoice(number="INV-3", total=9999.0), db)
    history = vendor_history("precision parts ltd.", db)  # the model may change the capitals
    assert history.startswith("2 completed payment(s) to 'precision parts ltd.', 1500.00 in total")


def test_vendor_history_treats_the_name_as_data_not_sql(db):
    pay(invoice(), db)
    assert vendor_history("x' OR '1'='1", db).startswith("No completed payments")


def test_clearing_payments_lets_an_invoice_be_paid_again(db):
    pay(invoice(), db)
    assert clear_payments(db) == 1
    assert check_duplicate(invoice(), db) == []
    assert pay(invoice(), db).status == "paid"
