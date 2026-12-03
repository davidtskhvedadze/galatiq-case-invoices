import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel

from pipeline.schema import Invoice
from pipeline.validate import DB_PATH, Flag, cents, normalize_invoice_number


class PaymentResult(BaseModel):
    status: Literal["paid", "duplicate", "failed"]
    invoice_number: str
    amount: float
    message: str


def mock_payment(vendor, amount):
    print(f"Paid {amount} to {vendor}")
    return {"status": "success"}


def connect(db_path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.execute(
        """CREATE TABLE IF NOT EXISTS payments (
            invoice_number TEXT PRIMARY KEY,
            vendor TEXT NOT NULL,
            amount_cents INTEGER NOT NULL,
            status TEXT NOT NULL,
            created_at TEXT NOT NULL
        )"""
    )
    return conn


def check_duplicate(invoice: Invoice, db_path: str = DB_PATH) -> list[Flag]:
    """Flag an invoice whose number already has a payment record."""
    key = normalize_invoice_number(invoice.invoice_number)
    if key is None:
        return []
    with closing(connect(db_path)) as conn:
        row = conn.execute(
            "SELECT amount_cents, status, created_at FROM payments WHERE invoice_number = ?", (key,)
        ).fetchone()
    if row is None:
        return []

    amount_cents, status, created_at = row
    earlier = f"{key} already has a payment record ({status}, {created_at[:10]}, {amount_cents / 100:.2f})"
    if invoice.total is not None and cents(invoice.total) == amount_cents:
        return [Flag(code="DUPLICATE_INVOICE", message=f"{earlier} for the same amount.")]
    return [Flag(code="REVISED_INVOICE", message=f"{earlier}; this version asks for a different amount.")]

def clear_payments(db_path: str = DB_PATH) -> int:
    """Forget every payment and say how many there were. For testing only: it lets the sample invoices be paid again."""
    with closing(connect(db_path)) as conn, conn:
        return conn.execute("DELETE FROM payments").rowcount


def vendor_history(vendor: str, db_path: str = DB_PATH) -> str:
    """What Acme has already paid this vendor, as one sentence of facts."""
    with closing(connect(db_path)) as conn:
        count, total_cents = conn.execute(
            "SELECT COUNT(*), COALESCE(SUM(amount_cents), 0) FROM payments"
            " WHERE status = 'paid' AND LOWER(vendor) = LOWER(?)",
            (vendor.strip(),),
        ).fetchone()
    if count == 0:
        return f"No completed payments to '{vendor}' on record."
    return f"{count} completed payment(s) to '{vendor}', {total_cents / 100:.2f} in total."

def pay(invoice: Invoice, db_path: str = DB_PATH) -> PaymentResult:
    key = normalize_invoice_number(invoice.invoice_number)
    if key is None or not invoice.vendor or invoice.total is None or invoice.total <= 0:
        raise ValueError("pay() needs an invoice number, a vendor and a positive total.")

    def result(status: str, message: str) -> PaymentResult:
        return PaymentResult(status=status, invoice_number=key, amount=invoice.total, message=message)

    with closing(connect(db_path)) as conn:
        # 1. Claim the invoice number. The primary key lets exactly one claim succeed.
        try:
            with conn:
                conn.execute(
                    "INSERT INTO payments VALUES (?, ?, ?, 'pending', ?)",
                    (key, invoice.vendor, cents(invoice.total), datetime.now(timezone.utc).isoformat()),
                )
        except sqlite3.IntegrityError:
            return result("duplicate", f"{key} already has a payment record. Nothing was paid.")

        # 2. Only the run that holds the claim calls the bank.
        try:
            succeeded = mock_payment(invoice.vendor, invoice.total).get("status") == "success"
        except Exception:
            succeeded = False

        # 3. Record what happened.
        with conn:
            conn.execute(
                "UPDATE payments SET status = ? WHERE invoice_number = ?", ("paid" if succeeded else "failed", key)
            )

    if succeeded:
        return result("paid", f"Paid {invoice.total:.2f} to {invoice.vendor}")
    return result("failed", f"The bank did not confirm payment for {key}. A person must check before any retry.")