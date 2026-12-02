import pytest

from run_all import why

BASE = {"error": None, "flags": [], "status": "paid", "policy_outcome": "approve", "concerns": []}


@pytest.mark.parametrize(
    "changes, expected",
    [
        ({}, "clean"),
        ({"status": "rejected", "flags": ["EXCEEDS_STOCK", "EXCEEDS_STOCK", "UNKNOWN_ITEM"]}, "EXCEEDS_STOCK, UNKNOWN_ITEM"),
        ({"status": "held", "policy_outcome": "review"}, "over the 10,000 limit"),
        ({"status": "held", "concerns": ["urgent payment request"]}, "model review: urgent payment request"),
        ({"status": "held", "error": "Could not read the invoice."}, "Could not read the invoice."),
    ],
)
def test_why(changes, expected):
    assert why({**BASE, **changes}) == expected