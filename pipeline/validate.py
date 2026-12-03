import re
import sqlite3
from collections import defaultdict
from datetime import date
from contextlib import closing

from pydantic import BaseModel

from pipeline.schema import Invoice

DB_PATH = "inventory.db"
SUPPORTED_CURRENCIES = {"USD"}


class Flag(BaseModel):
    code: str
    message: str


def normalize_item(name: str) -> str:
    """'Widget A' and 'WidgetA (rush order)' both become 'widgeta'."""
    without_remarks = re.sub(r"\(.*?\)", "", name)
    return re.sub(r"\s+", "", without_remarks).lower()

def normalize_invoice_number(raw: str | None) -> str | None:
    """'1002', 'INV 1012' and 'INV-1004' all become keys like 'INV-1004'."""
    digits = re.search(r"\d+", raw or "")
    return f"INV-{digits.group()}" if digits else None

def lookup_inventory(item: str, db_path: str = DB_PATH) -> tuple[str, int, float | None] | None:
    """Return (catalog name, stock, list price) for an item, or None if it is not stocked."""
    with closing(sqlite3.connect(db_path)) as conn:
        return conn.execute(
            "SELECT item, stock, unit_price FROM inventory WHERE REPLACE(LOWER(item), ' ', '') = ?",
            (normalize_item(item),),
        ).fetchone()

def cents(amount: float) -> int:
    return round(amount * 100)
def validate(invoice: Invoice, db_path: str = DB_PATH) -> list[Flag]:
    flags: list[Flag] = []

    def flag(code: str, message: str) -> None:
        flags.append(Flag(code=code, message=message))

    # 1. Required fields
    if normalize_invoice_number(invoice.invoice_number) is None:
        flag("MISSING_INVOICE_NUMBER", "No usable invoice number, so a duplicate payment could not be detected.")
    if not invoice.vendor:
        flag("MISSING_VENDOR", "No vendor name on the invoice.")
    if not invoice.due_date:
        flag("MISSING_DUE_DATE", "No due date on the invoice.")
    else:
        try:
            date.fromisoformat(invoice.due_date)
        except ValueError:
            flag("INVALID_DUE_DATE", f"Due date '{invoice.due_date}' is not a calendar date.")
    if not invoice.items:
        flag("NO_ITEMS", "The invoice has no line items.")
    if invoice.currency not in SUPPORTED_CURRENCIES:
        flag("UNSUPPORTED_CURRENCY", f"Currency {invoice.currency} is not supported.")

    # 2. Each line against the inventory database
    requested: dict[str, int] = defaultdict(int)
    in_stock: dict[str, int] = {}
    for line in invoice.items:
        if line.quantity <= 0:
            flag("INVALID_QUANTITY", f"{line.item}: quantity {line.quantity} is not positive.")
        row = lookup_inventory(line.item, db_path)
        if row is None:
            flag("UNKNOWN_ITEM", f"{line.item} is not in the inventory database.")
            continue
        name, stock, list_price = row
        requested[name] += line.quantity
        in_stock[name] = stock
        if list_price is not None and line.unit_price is not None and cents(line.unit_price) != cents(list_price):
            flag("PRICE_MISMATCH", f"{name}: invoiced at {line.unit_price:.2f}, list price is {list_price:.2f}.")
    
    # 3. Stock, summed per item across all lines
    for name, quantity in requested.items():
        if quantity > in_stock[name]:
            flag("EXCEEDS_STOCK", f"{name}: {quantity} requested across all lines, {in_stock[name]} in stock.")

    # 4. Arithmetic, in whole cents
    if invoice.total is None:
        flag("MISSING_TOTAL", "No total amount on the invoice.")
    else:
        if invoice.total <= 0:
            flag("NON_POSITIVE_TOTAL", f"Total {invoice.total:.2f} is not a positive amount.")
        if invoice.items and all(line.unit_price is not None for line in invoice.items):
            lines = sum(cents(line.quantity * line.unit_price) for line in invoice.items)
            if invoice.subtotal is not None and cents(invoice.subtotal) != lines:
                flag("SUBTOTAL_MISMATCH", f"Lines add up to {lines / 100:.2f}, subtotal says {invoice.subtotal:.2f}.")
            expected = lines + cents(invoice.tax or 0) + cents(invoice.shipping or 0)
            if cents(invoice.total) != expected:
                flag("TOTAL_MISMATCH", f"Lines, tax and shipping add up to {expected / 100:.2f}, total says {invoice.total:.2f}.")

    return flags