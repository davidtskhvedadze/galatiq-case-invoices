import pytest

from pipeline.approve import REJECT_CODES, apply_policy, stricter
from pipeline.schema import Invoice, LineItem
from pipeline.validate import Flag


def invoice(total):
    return Invoice(vendor="Test Co.", items=[LineItem(item="WidgetA", quantity=1)], total=total)


def flag(code):
    return Flag(code=code, message=f"{code} message")


def test_clean_invoice_under_the_limit_is_approved():
    assert apply_policy(invoice(5000.0), []).outcome == "approve"


@pytest.mark.parametrize("code", sorted(REJECT_CODES))
def test_every_reject_code_rejects(code):
    assert apply_policy(invoice(5000.0), [flag(code)]).outcome == "reject"


def test_price_mismatch_goes_to_a_person():
    assert apply_policy(invoice(5000.0), [flag("PRICE_MISMATCH")]).outcome == "review"


def test_clean_invoice_over_the_limit_goes_to_a_person():
    result = apply_policy(invoice(10000.01), [])
    assert result.outcome == "review"
    assert "VP sign-off" in result.reasons[0]


def test_exactly_at_the_limit_is_still_approved():
    assert apply_policy(invoice(10000.0), []).outcome == "approve"


def test_reject_wins_over_review():
    result = apply_policy(invoice(50000.0), [flag("PRICE_MISMATCH"), flag("EXCEEDS_STOCK")])
    assert result.outcome == "reject"
    assert result.reasons == ["EXCEEDS_STOCK message"]


def test_unknown_flag_code_fails_closed():
    assert apply_policy(invoice(5000.0), [flag("SOMETHING_NEW")]).outcome == "review"


def test_stricter_picks_the_more_cautious_outcome():
    assert stricter("approve", "review") == "review"
    assert stricter("reject", "approve") == "reject"
    assert stricter("review", "review") == "review"