"""Process every invoice in a folder, in file-name order.

Every stage line and result line goes to results.jsonl. A summary table is printed at the end.
"""
import argparse
from pathlib import Path

from main import process, summary


def why(result: dict) -> str:
    """One short phrase for the summary table."""
    if result["error"]:
        return result["error"]
    if result["flags"]:
        return ", ".join(dict.fromkeys(result["flags"]))
    if result["status"] == "paid":
        return "clean"
    if result["policy_outcome"] == "review":
        return "over the 10,000 limit"
    return "model review: " + ("; ".join(result["concerns"]) or "the critic did not agree")


def main() -> None:
    parser = argparse.ArgumentParser(description="Process every invoice in a folder.")
    parser.add_argument("--invoice_dir", default="data/invoices")
    parser.add_argument("--log_path", default="results.jsonl")
    args = parser.parse_args()

    paths = sorted(p for p in Path(args.invoice_dir).iterdir() if p.is_file() and not p.name.startswith("."))
    rows = []
    with open(args.log_path, "w") as log:
        for path in paths:
            result = summary(process(str(path), out=log))
            total = "" if result["total"] is None else f"{result['total']:,.2f}"
            rows.append(f"| {path.name} | {result['invoice_number'] or ''} | {total} | {result['status']} | {why(result)} |")
            print(f"{path.name}: {result['status']}", flush=True)

    print("\n| File | Invoice | Total | Status | Why |")
    print("|---|---|---|---|---|")
    print("\n".join(rows))


if __name__ == "__main__":
    main()