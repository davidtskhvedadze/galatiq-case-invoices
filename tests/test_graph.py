import sqlite3
from unittest.mock import patch

import pytest

from pipeline.approve import Critique, Proposal
from pipeline.graph import run
from pipeline.schema import Invoice, LineItem


@pytest.fixture
def db(tmp_path):
    path = str(tmp_path / "inventory.db")
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE inventory (item TEXT PRIMARY KEY, stock INTEGER, unit_price REAL)")
    conn.execute("INSERT INTO inventory VALUES ('WidgetA', 15, 250.0), ('WidgetB', 10, 500.0), ('GadgetX', 5, 750.0)")
    conn.commit()
    conn.close()
    return path


def invoice(quantity=4, total=1000.0, number="INV-1"):
    return Invoice(
        invoice_number=number,
        vendor="Test Co.",
        due_date="2026-02-01",
        items=[LineItem(item="WidgetA", quantity=quantity, unit_price=250.0)],
        total=total,
    )


CLEAN = invoice()
OVER_STOCK = invoice(quantity=20, total=5000.0)  # 20 WidgetA requested, 15 in stock
AGREE = Critique(agrees=True)
DISAGREE = Critique(agrees=False, issues=["The reasoning ignores the urgent-payment note."])


def proposal(outcome):
    return Proposal(outcome=outcome, reasoning=f"Model says {outcome}.")


def process(db, extracted, proposals, critiques):
    """Run the whole graph with the model and the bank faked."""
    with (
        patch("pipeline.graph.load_text", return_value="invoice text"),
        patch("pipeline.graph.extract", return_value=extracted),
        patch("pipeline.graph.propose", side_effect=proposals) as propose,
        patch("pipeline.graph.critique", side_effect=critiques) as critique,
        patch("pipeline.pay.mock_payment", return_value={"status": "success"}) as bank,
    ):
        return run("any.txt", db), propose, critique, bank


def test_clean_invoice_is_approved_and_paid(db):
    state, propose, critique, bank = process(db, CLEAN, [proposal("approve")], [AGREE])
    assert state["status"] == "paid"
    assert state["payment"].status == "paid"
    assert propose.call_count == 1 and critique.call_count == 1 and bank.call_count == 1


def test_model_cannot_approve_what_policy_rejects(db):
    state, _, _, bank = process(db, OVER_STOCK, [proposal("approve")], [AGREE])
    assert state["decision"].policy_outcome == "reject"
    assert state["decision"].proposed_outcome == "approve"
    assert state["status"] == "rejected"
    assert bank.call_count == 0


def test_model_can_be_stricter_than_policy(db):
    state, _, _, bank = process(db, CLEAN, [proposal("review")], [AGREE])
    assert state["decision"].policy_outcome == "approve"
    assert state["status"] == "held"
    assert bank.call_count == 0


def test_critic_feedback_reaches_the_next_proposal(db):
    state, propose, _, _ = process(db, CLEAN, [proposal("review"), proposal("approve")], [DISAGREE, AGREE])
    assert propose.call_args_list[1].kwargs["feedback"] == DISAGREE.issues
    assert state["decision"].revisions == 1
    assert state["status"] == "paid"


def test_loop_stops_after_two_revisions_and_never_pays_without_the_critic(db):
    state, propose, critique, bank = process(db, CLEAN, [proposal("approve")] * 3, [DISAGREE] * 3)
    assert propose.call_count == 3 and critique.call_count == 3
    assert state["decision"].revisions == 2
    assert state["decision"].critic_agreed is False
    assert state["status"] == "held"
    assert bank.call_count == 0


def test_approver_failure_holds_the_invoice(db):
    state, _, _, bank = process(db, CLEAN, [TimeoutError("model timed out")], [AGREE])
    assert state["status"] == "held"
    assert "TimeoutError" in state["decision"].reasoning
    assert bank.call_count == 0


def test_critic_failure_holds_the_invoice(db):
    state, _, _, bank = process(db, CLEAN, [proposal("approve")], [TimeoutError("model timed out")])
    assert state["status"] == "held"
    assert bank.call_count == 0


def test_model_failure_does_not_soften_a_rejection(db):
    state, _, _, _ = process(db, OVER_STOCK, [TimeoutError("model timed out")], [AGREE])
    assert state["status"] == "rejected"


def test_total_over_the_limit_is_held_even_when_the_model_approves(db):
    big = Invoice(
        invoice_number="INV-2",
        vendor="Test Co.",
        due_date="2026-02-01",
        items=[LineItem(item="WidgetA", quantity=15, unit_price=250.0), LineItem(item="GadgetX", quantity=5, unit_price=750.0), LineItem(item="WidgetB", quantity=10, unit_price=500.0)],
        total=12500.0,
    )
    state, _, _, bank = process(db, big, [proposal("approve")], [AGREE])
    assert state["flags"] == []
    assert state["status"] == "held"
    assert bank.call_count == 0


def test_same_invoice_twice_is_paid_once(db):
    first, _, _, bank_first = process(db, CLEAN, [proposal("approve")], [AGREE])
    second, _, _, bank_second = process(db, CLEAN, [proposal("approve")], [AGREE])
    assert first["status"] == "paid"
    assert [f.code for f in second["flags"]] == ["DUPLICATE_INVOICE"]
    assert second["status"] == "rejected"
    assert bank_first.call_count == 1 and bank_second.call_count == 0


def test_revised_invoice_goes_to_a_person(db):  # invoice_1004_revised.json
    process(db, CLEAN, [proposal("approve")], [AGREE])
    state, _, _, bank = process(db, invoice(quantity=8, total=2000.0), [proposal("approve")], [AGREE])
    assert [f.code for f in state["flags"]] == ["REVISED_INVOICE"]
    assert state["status"] == "held"
    assert bank.call_count == 0


def test_unreadable_file_is_held_and_the_model_is_never_asked(db):
    with patch("pipeline.graph.propose") as propose:
        state = run("no/such/file.txt", db)
    assert state["status"] == "held"
    assert "FileNotFoundError" in state["error"]
    assert propose.call_count == 0


def test_unexpected_crash_is_held_not_raised(db):
    with patch("pipeline.graph.load_text", return_value="text"), patch("pipeline.graph.extract", return_value=CLEAN):
        state = run("any.txt", "/no/such/folder/inventory.db")
    assert state["status"] == "held"
    assert "Pipeline error" in state["error"]


def test_each_stage_is_reported_in_order(db):
    stages = []
    with (
        patch("pipeline.graph.load_text", return_value="invoice text"),
        patch("pipeline.graph.extract", return_value=CLEAN),
        patch("pipeline.graph.propose", side_effect=[proposal("review"), proposal("approve")]),
        patch("pipeline.graph.critique", side_effect=[DISAGREE, AGREE]),
        patch("pipeline.pay.mock_payment", return_value={"status": "success"}),
    ):
        state = run("any.txt", db, on_stage=lambda stage, update: stages.append(stage))
    assert stages == ["ingest", "validate", "propose", "critique", "propose", "critique", "decide", "pay"]
    assert state["status"] == "paid"

def test_bank_failure_is_held_and_never_reported_as_paid(db):
    with (
        patch("pipeline.graph.load_text", return_value="invoice text"),
        patch("pipeline.graph.extract", return_value=CLEAN),
        patch("pipeline.graph.propose", side_effect=[proposal("approve")]),
        patch("pipeline.graph.critique", side_effect=[AGREE]),
        patch("pipeline.pay.mock_payment", side_effect=ConnectionError("bank is down")),
    ):
        state = run("any.txt", db)
    assert state["decision"].outcome == "approve"
    assert state["payment"].status == "failed"
    assert state["status"] == "held"