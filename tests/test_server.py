import json
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

import server

INVOICE = {
    "invoice_number": "INV-1", "vendor": "Test Co.", "items": [{"item": "WidgetA", "quantity": 4, "unit_price": 250.0, "note": None}],
    "subtotal": None, "tax": None, "shipping": None, "total": 1000.0, "currency": "USD", "due_date": "2026-02-01", "notes": None,
}
RESULT = {
    "status": "paid", "invoice_number": "INV-1", "vendor": "Test Co.", "total": 1000.0, "flags": [],
    "policy_outcome": "approve", "concerns": [], "error": None,
}
STAGES = [
    {"stage": "ingest", "invoice": INVOICE},
    {"stage": "validate", "flags": [], "policy": {"outcome": "approve", "reasons": ["All validation checks passed."]}, "revisions": 0},
    {"stage": "pay", "payment": {"status": "paid", "message": "Paid 1000.00 to Test Co."}, "status": "paid"},
]


def log_lines(path="data/invoices/a.txt", **changes):
    records = [{"event": "stage", "invoice_path": path, **stage} for stage in STAGES]
    records.append({"event": "result", "invoice_path": path, **RESULT, **changes})
    return "\n".join(json.dumps(record) for record in records) + "\n"


@pytest.fixture
def client(tmp_path, monkeypatch):
    (tmp_path / "data" / "invoices").mkdir(parents=True)
    (tmp_path / "data" / "invoices" / "a.txt").write_text("an invoice")
    (tmp_path / "data" / "invoices" / ".DS_Store").write_text("not an invoice")
    monkeypatch.chdir(tmp_path)
    return TestClient(server.app)


def test_results_are_empty_before_any_run(client):
    body = client.get("/api/results").json()
    assert body["invoices"] == []
    assert body["totals"] == {"paid": 0, "held": 0, "rejected": 0, "amount_paid": 0}


def test_results_give_totals_and_each_invoice_with_its_result_last(client, tmp_path):
    held = log_lines("data/invoices/b.txt", status="held", flags=["PRICE_MISMATCH"])
    (tmp_path / "results.jsonl").write_text("a progress line, not JSON\n" + log_lines() + held)
    body = client.get("/api/results").json()
    assert body["totals"] == {"paid": 1, "held": 1, "rejected": 0, "amount_paid": 1000.0}
    assert [invoice["file"] for invoice in body["invoices"]] == ["a.txt", "b.txt"]
    assert [invoice["why"] for invoice in body["invoices"]] == ["clean", "PRICE_MISMATCH"]
    assert body["invoices"][0]["records"][-1]["event"] == "result"


def test_results_leave_out_an_invoice_that_is_still_running(client, tmp_path):
    unfinished = "\n".join(log_lines("data/invoices/b.txt").splitlines()[:2]) + "\n"
    (tmp_path / "results.jsonl").write_text(log_lines() + unfinished)
    body = client.get("/api/results").json()
    assert [invoice["file"] for invoice in body["invoices"]] == ["a.txt"]
    assert body["totals"]["paid"] == 1


def test_file_list_leaves_out_hidden_files(client):
    assert client.get("/api/files").json() == ["a.txt"]


def test_process_runs_the_pipeline_and_sends_one_line_per_record(client):
    def fake_process(invoice_path, out=None):
        for line in log_lines(invoice_path).splitlines():
            print(line, file=out, flush=True)  # the way main.emit writes

    with patch("server.process", fake_process):
        response = client.post("/api/process", json={"file": "a.txt"})
    records = [json.loads(line) for line in response.text.splitlines()]
    assert response.status_code == 200
    assert [record.get("stage") for record in records] == ["ingest", "validate", "pay", None]
    assert records[-1]["status"] == "paid"


def test_process_ends_the_response_when_the_pipeline_crashes(client):
    def crashing_process(invoice_path, out=None):
        print(log_lines(invoice_path).splitlines()[0], file=out, flush=True)
        raise RuntimeError("pipeline crashed")

    with patch("server.process", crashing_process), patch("threading.excepthook"):
        response = client.post("/api/process", json={"file": "a.txt"})
    assert [json.loads(line)["stage"] for line in response.text.splitlines()] == ["ingest"]


@pytest.mark.parametrize("name", ["missing.txt", "../../.env", ".DS_Store"])
def test_process_refuses_a_file_that_is_not_in_the_invoice_folder(client, name):
    with patch("server.process") as pipeline:
        response = client.post("/api/process", json={"file": name})
    assert response.status_code == 404
    assert pipeline.call_count == 0


def test_run_all_starts_clean_processes_every_file_and_replaces_the_log(client, tmp_path, monkeypatch):
    monkeypatch.setenv("XAI_API_KEY", "test-key-value")
    (tmp_path / "data" / "invoices" / "b.txt").write_text("another invoice")
    (tmp_path / "results.jsonl").write_text("an older batch\n")
    order = []

    def fake_process(invoice_path, out=None):
        order.append(invoice_path)
        print(log_lines(invoice_path), file=out, end="", flush=True)

    with patch("server.process", fake_process), patch("server.clear_payments", side_effect=lambda: order.append("cleared")):
        response = client.post("/api/run-all", json={"confirm": True})
    assert order == ["cleared", "data/invoices/a.txt", "data/invoices/b.txt"]
    assert len(response.text.splitlines()) == 8
    assert (tmp_path / "results.jsonl").read_text() == response.text
    assert [invoice["file"] for invoice in client.get("/api/results").json()["invoices"]] == ["a.txt", "b.txt"]


def test_run_all_without_a_key_changes_nothing(client, tmp_path, monkeypatch):
    monkeypatch.delenv("XAI_API_KEY", raising=False)
    (tmp_path / "results.jsonl").write_text(log_lines())
    with patch("server.clear_payments") as clear, patch("server.process") as pipeline:
        response = client.post("/api/run-all", json={"confirm": True})
    assert response.status_code == 409
    assert clear.call_count == 0 and pipeline.call_count == 0
    assert (tmp_path / "results.jsonl").read_text() == log_lines()


def test_reset_clears_the_remembered_payments_and_keeps_the_results(client, tmp_path):
    (tmp_path / "results.jsonl").write_text(log_lines())
    with patch("server.clear_payments", return_value=6):
        response = client.post("/api/reset", json={"confirm": True})
    assert response.json() == {"cleared": 6}
    assert (tmp_path / "results.jsonl").read_text() == log_lines()


@pytest.mark.parametrize("path", ["/api/reset", "/api/run-all"])
def test_erasing_needs_a_json_confirmation(client, path):
    with patch("server.clear_payments") as clear, patch("server.process") as pipeline:
        assert client.post(path).status_code == 422
        assert client.post(path, json={"confirm": False}).status_code == 422
        assert client.post(path, content='{"confirm": true}', headers={"Content-Type": "text/plain"}).status_code == 422
    assert clear.call_count == 0
    assert pipeline.call_count == 0


def test_status_says_whether_a_key_is_set_and_never_shows_it(client, monkeypatch):
    monkeypatch.setenv("XAI_API_KEY", "test-key-value")
    response = client.get("/api/status")
    assert response.json() == {"live": True}
    assert "test-key-value" not in response.text
    monkeypatch.delenv("XAI_API_KEY")
    assert client.get("/api/status").json() == {"live": False}


def test_looking_at_recorded_results_never_runs_the_pipeline(client, tmp_path):
    (tmp_path / "results.jsonl").write_text(log_lines())
    with patch("server.process") as pipeline:
        for path in ["/", "/api/results", "/api/files", "/api/status"]:
            assert client.get(path).status_code == 200
    assert pipeline.call_count == 0


def test_the_page_is_served_at_the_root(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "Acme invoice processing" in response.text


OUTSIDE = ["http://", "https://", "//fonts.", "@import"]


@pytest.mark.parametrize("name", ["index.html", "app.css"])
def test_the_built_page_loads_nothing_from_the_internet(name):
    source = (server.WEB_DIR / name).read_text()
    assert not [mark for mark in OUTSIDE if mark in source]


def test_the_page_source_names_no_outside_address():
    # The built app.js also contains React itself, whose error messages mention react.dev.
    # So this checks the code written for this page, which is what decides where requests go.
    for path in (server.WEB_DIR.parent / "src").rglob("*.*"):
        source = path.read_text()
        assert not [mark for mark in OUTSIDE if mark in source], path.name


def test_the_docs_page_that_needs_a_cdn_is_off(client):
    assert client.get("/docs").status_code == 404
    assert client.get("/openapi.json").status_code == 404
