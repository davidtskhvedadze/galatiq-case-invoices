"""Web page for accounts payable staff: batch results, one invoice's story, and a single-invoice runner.

Start it with: python server.py
Everything is served from this machine. The page loads no fonts, scripts or styles from the internet.
The page is a React app. Its source is in frontend/src and the built files this server serves are in frontend/dist.
"""
import json
import os
import queue
import threading
from pathlib import Path
from typing import Literal

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from main import process
from pipeline.pay import clear_payments
from run_all import why

LOG_PATH = Path("results.jsonl")
INVOICE_DIR = Path("data/invoices")
WEB_DIR = Path(__file__).parent / "frontend" / "dist"

# FastAPI's built-in /docs page loads its scripts from a CDN, so it is switched off.
app = FastAPI(title="Acme invoice processing", docs_url=None, redoc_url=None, openapi_url=None)


class ProcessRequest(BaseModel):
    file: str


class Confirm(BaseModel):
    """The body of the two requests that erase something. Because it has to be JSON, another web page
    open in the same browser cannot trigger them with a plain form post."""

    confirm: Literal[True]


def load_runs(path: Path) -> dict[str, list[dict]]:
    """Group the log lines by invoice file, in the order they were processed."""
    runs: dict[str, list[dict]] = {}
    if not path.exists():
        return runs
    for line in path.read_text().splitlines():
        if line.startswith("{"):
            record = json.loads(line)
            runs.setdefault(Path(record["invoice_path"]).name, []).append(record)
    return runs


def invoice_files() -> list[str]:
    return sorted(p.name for p in INVOICE_DIR.iterdir() if p.is_file() and not p.name.startswith("."))


@app.get("/api/results")
def results() -> dict:
    """Everything the results view shows: the totals and each invoice's records, result last."""
    # While a batch is running, the invoice in progress has stage lines but no result yet. It is left out.
    runs = {name: records for name, records in load_runs(LOG_PATH).items() if records[-1]["event"] == "result"}
    final = [records[-1] for records in runs.values()]
    paid = [r for r in final if r["status"] == "paid"]
    return {
        "totals": {
            "paid": len(paid),
            "held": sum(r["status"] == "held" for r in final),
            "rejected": sum(r["status"] == "rejected" for r in final),
            "amount_paid": sum(r["total"] for r in paid),
        },
        "invoices": [{"file": name, "why": why(records[-1]), "records": records} for name, records in runs.items()],
    }


@app.get("/api/status")
def status() -> dict:
    """Whether live processing can work. Says only whether a key is set, never the key itself."""
    return {"live": bool(os.environ.get("XAI_API_KEY"))}


@app.get("/api/files")
def files() -> list[str]:
    return invoice_files()


def stream_lines(work):
    """Run work(out) on a thread and yield each line it writes to out as soon as it is written,
    so the page can show progress stage by stage."""
    lines: queue.Queue[str | None] = queue.Queue()

    class Lines:
        """Stands in for the log file that process() writes to."""

        def write(self, text: str) -> None:
            if text.strip():
                lines.put(text.strip() + "\n")

        def flush(self) -> None:
            pass

    def run() -> None:
        try:
            work(Lines())
        finally:
            lines.put(None)  # tells the loop below that the run is over, even after a crash

    threading.Thread(target=run, daemon=True).start()
    while (line := lines.get()) is not None:
        yield line


class Both:
    """Writes every line to two places: the log file and the page."""

    def __init__(self, *outs) -> None:
        self.outs = outs

    def write(self, text: str) -> None:
        for out in self.outs:
            out.write(text)

    def flush(self) -> None:
        for out in self.outs:
            out.flush()


def run_batch(page) -> None:
    """A fresh batch: forget earlier payments, then process every sample invoice in file-name order.
    It replaces results.jsonl, the same file run_all.py writes."""
    clear_payments()
    with LOG_PATH.open("w") as log:
        for name in invoice_files():
            process(str(INVOICE_DIR / name), out=Both(log, page))


@app.post("/api/process")
def process_invoice(request: ProcessRequest) -> StreamingResponse:
    """Run one invoice through the real pipeline. Sends one JSON line per stage as it finishes, result last."""
    if request.file not in invoice_files():
        raise HTTPException(status_code=404, detail=f"No invoice file named '{request.file}'.")
    path = str(INVOICE_DIR / request.file)
    return StreamingResponse(stream_lines(lambda page: process(path, out=page)), media_type="application/x-ndjson")


@app.post("/api/run-all")
def run_all_invoices(request: Confirm) -> StreamingResponse:
    """Run every sample invoice through the real pipeline, from a clean payment history. Sends the same lines as /api/process."""
    # Without a key every invoice would come back held, and that would replace a good recorded batch.
    if not os.environ.get("XAI_API_KEY"):
        raise HTTPException(status_code=409, detail="No XAI_API_KEY was found in .env, so the batch was not started. Add the key and restart the server.")
    return StreamingResponse(stream_lines(run_batch), media_type="application/x-ndjson")


@app.post("/api/reset")
def reset(request: Confirm) -> dict:
    """For testing: forget the remembered payments, so a sample invoice can be paid again. The recorded results stay."""
    return {"cleared": clear_payments()}


app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000)
