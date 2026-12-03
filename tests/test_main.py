import json
from unittest.mock import patch

import pytest

from main import main
from pipeline.pay import PaymentResult
from pipeline.schema import Invoice, LineItem

INVOICE = Invoice(invoice_number="INV-1", vendor="Test Co.", total=1000.0, items=[LineItem(item="WidgetA", quantity=4)])
PAYMENT = PaymentResult(status="paid", invoice_number="INV-1", amount=1000.0, message="Paid 1000.00 to Test Co.")


def fake_run(final_state):
    """Stand in for graph.run: report one stage, then return the given final state."""

    def run(invoice_path, on_stage=None):
        on_stage("ingest", {"invoice": INVOICE})
        return {"invoice_path": invoice_path, **final_state}

    return run


def run_cli(capsys, final_state):
    with patch("main.run", fake_run(final_state)), patch("sys.argv", ["main.py", "--invoice_path=any.txt"]):
        exit_code = main()
    lines = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    return exit_code, lines


def test_every_line_is_json_and_the_last_one_is_the_result(capsys):
    exit_code, lines = run_cli(capsys, {"invoice": INVOICE, "flags": [], "payment": PAYMENT, "status": "paid"})
    assert exit_code == 0
    assert lines[0]["event"] == "stage" and lines[0]["stage"] == "ingest"
    assert lines[0]["invoice"]["vendor"] == "Test Co."
    assert lines[-1]["event"] == "result"
    assert lines[-1]["status"] == "paid" and lines[-1]["payment"] == "paid" and lines[-1]["total"] == 1000.0


def test_a_pipeline_error_gives_exit_code_1(capsys):
    exit_code, lines = run_cli(capsys, {"status": "held", "error": "Could not read the invoice."})
    assert exit_code == 1
    assert lines[-1]["status"] == "held" and lines[-1]["error"] == "Could not read the invoice."


def test_invoice_path_is_required():
    with patch("sys.argv", ["main.py"]), pytest.raises(SystemExit):
        main()