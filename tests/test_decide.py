from unittest.mock import patch

from approve import Critique, Proposal, decide
from schema import Invoice, LineItem
from validate import Flag

CLEAN = Invoice(vendor="Test Co.", items=[LineItem(item="WidgetA", quantity=1)], total=5000.0)
STOCK_FLAG = [Flag(code="EXCEEDS_STOCK", message="WidgetA: 20 requested, 15 in stock.")]

AGREE = Critique(agrees=True)
DISAGREE = Critique(agrees=False, issues=["The reasoning ignores the urgent-payment note."])


def proposal(outcome):
    return Proposal(outcome=outcome, reasoning=f"Model says {outcome}.")


def run(invoice, flags, proposals, critiques):
    with patch("approve.propose", side_effect=proposals) as propose, patch("approve.critique", side_effect=critiques) as critique:
        return decide(invoice, flags), propose, critique


def test_clean_invoice_the_model_agrees_with_is_approved():
    decision, propose, critique = run(CLEAN, [], [proposal("approve")], [AGREE])
    assert decision.outcome == "approve"
    assert decision.revisions == 0
    assert propose.call_count == 1 and critique.call_count == 1


def test_model_cannot_approve_what_policy_rejects():
    decision, _, _ = run(CLEAN, STOCK_FLAG, [proposal("approve")], [AGREE])
    assert decision.policy_outcome == "reject"
    assert decision.proposed_outcome == "approve"
    assert decision.outcome == "reject"


def test_model_can_be_stricter_than_policy():
    decision, _, _ = run(CLEAN, [], [proposal("review")], [AGREE])
    assert decision.policy_outcome == "approve"
    assert decision.outcome == "review"


def test_critic_feedback_reaches_the_next_proposal():
    decision, propose, critique = run(CLEAN, [], [proposal("approve"), proposal("review")], [DISAGREE, AGREE])
    assert decision.revisions == 1
    assert propose.call_args_list[1].kwargs["feedback"] == DISAGREE.issues
    assert decision.outcome == "review"


def test_loop_stops_after_two_revisions_and_never_approves_without_the_critic():
    decision, propose, critique = run(CLEAN, [], [proposal("approve")] * 3, [DISAGREE] * 3)
    assert propose.call_count == 3 and critique.call_count == 3
    assert decision.revisions == 2
    assert decision.critic_agreed is False
    assert decision.outcome == "review"


def test_model_failure_sends_the_invoice_to_a_person():
    decision, _, _ = run(CLEAN, [], [TimeoutError("model timed out")], [AGREE])
    assert decision.outcome == "review"
    assert decision.proposed_outcome is None
    assert "TimeoutError" in decision.reasoning


def test_model_failure_does_not_soften_a_rejection():
    decision, _, _ = run(CLEAN, STOCK_FLAG, [TimeoutError("model timed out")], [AGREE])
    assert decision.outcome == "reject"