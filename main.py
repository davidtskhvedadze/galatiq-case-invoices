import argparse
import json
import sys
from datetime import datetime, timezone

from pydantic import BaseModel

from pipeline.graph import State, run


def emit(event: str, out=None, **fields) -> None:
    """Write one JSON object per line. out is a file, or None for the screen."""
    record = {"time": datetime.now(timezone.utc).isoformat(timespec="seconds"), "event": event, **fields}
    print(json.dumps(record, default=lambda v: v.model_dump() if isinstance(v, BaseModel) else str(v)), file=out, flush=True)


def summary(state: State) -> dict:
    invoice, decision, payment = state.get("invoice"), state.get("decision"), state.get("payment")
    return {
        "invoice_path": state["invoice_path"],
        "status": state["status"],
        "invoice_number": invoice.invoice_number if invoice else None,
        "vendor": invoice.vendor if invoice else None,
        "total": invoice.total if invoice else None,
        "flags": [flag.code for flag in state.get("flags", [])],
        "reasons": decision.policy_reasons if decision else [],
        "model_reasoning": decision.reasoning if decision else None,
        "policy_outcome": decision.policy_outcome if decision else None,
        "concerns": decision.concerns if decision else [],
        "revisions": decision.revisions if decision else 0,
        "payment": payment.status if payment else None,
        "error": state.get("error"),
    }


def process(invoice_path: str, out=None) -> State:
    """Run one invoice. Write a line per stage and a result line to out (the screen by default)."""

    def on_stage(stage: str, update: dict) -> None:
        emit("stage", out, invoice_path=invoice_path, stage=stage, **{k: v for k, v in update.items() if k != "case"})

    state = run(invoice_path, on_stage=on_stage)
    emit("result", out, **summary(state))
    return state


def main() -> int:
    parser = argparse.ArgumentParser(description="Process one invoice: ingest, validate, approve, pay.")
    parser.add_argument("--invoice_path", required=True, help="Path to a .txt, .json, .csv, .xml or .pdf invoice.")
    args = parser.parse_args()
    return 1 if "error" in process(args.invoice_path) else 0


if __name__ == "__main__":
    sys.exit(main())