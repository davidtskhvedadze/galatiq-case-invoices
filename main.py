import argparse
import json
import sys
from datetime import datetime, timezone

from pydantic import BaseModel

from graph import State, run


def emit(event: str, **fields) -> None:
    """Print one JSON object per line, so the output can be read by a person or filtered by a program."""
    record = {"time": datetime.now(timezone.utc).isoformat(timespec="seconds"), "event": event, **fields}
    print(json.dumps(record, default=lambda v: v.model_dump() if isinstance(v, BaseModel) else str(v)), flush=True)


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
        "revisions": decision.revisions if decision else 0,
        "payment": payment.status if payment else None,
        "error": state.get("error"),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Process one invoice: ingest, validate, approve, pay.")
    parser.add_argument("--invoice_path", required=True, help="Path to a .txt, .json, .csv, .xml or .pdf invoice.")
    args = parser.parse_args()

    def on_stage(stage: str, update: dict) -> None:
        emit("stage", invoice_path=args.invoice_path, stage=stage, **{k: v for k, v in update.items() if k != "case"})

    state = run(args.invoice_path, on_stage=on_stage)
    emit("result", **summary(state))
    return 1 if "error" in state else 0


if __name__ == "__main__":
    sys.exit(main())