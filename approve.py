from typing import Literal

from pydantic import BaseModel

from schema import Invoice
from validate import Flag

Outcome = Literal["approve", "review", "reject"]

HIGH_VALUE_THRESHOLD = 10_000

# The vendor has to fix these and resubmit. Nobody at Acme can approve them as they stand.
REJECT_CODES = {
    "NO_ITEMS",
    "MISSING_VENDOR",
    "MISSING_TOTAL",
    "NON_POSITIVE_TOTAL",
    "INVALID_QUANTITY",
    "UNKNOWN_ITEM",
    "EXCEEDS_STOCK",
    "SUBTOTAL_MISMATCH",
    "TOTAL_MISMATCH",
}

STRICTNESS = {"approve": 0, "review": 1, "reject": 2}


class PolicyResult(BaseModel):
    outcome: Outcome
    reasons: list[str]


def stricter(a: Outcome, b: Outcome) -> Outcome:
    """Return whichever outcome is more cautious."""
    return a if STRICTNESS[a] >= STRICTNESS[b] else b


def apply_policy(invoice: Invoice, flags: list[Flag]) -> PolicyResult:
    """The most lenient outcome the rules allow. No model can go above it."""
    rejections = [f.message for f in flags if f.code in REJECT_CODES]
    if rejections:
        return PolicyResult(outcome="reject", reasons=rejections)

    # Any other flag, including a code this policy has never seen, needs a person.
    reasons = [f.message for f in flags]
    if invoice.total is not None and invoice.total > HIGH_VALUE_THRESHOLD:
        reasons.append(
            f"Total {invoice.total:,.2f} is over the {HIGH_VALUE_THRESHOLD:,} limit and needs VP sign-off."
        )
    if reasons:
        return PolicyResult(outcome="review", reasons=reasons)

    return PolicyResult(
        outcome="approve",
        reasons=["All validation checks passed and the total is within the auto-approval limit."],
    )