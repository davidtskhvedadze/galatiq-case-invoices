# Invoice processing agent for Acme Corp

My solution to the Galatiq invoice case. The original brief is in [ASSIGNMENT.md](ASSIGNMENT.md).

The system reads an invoice in any of five file formats, checks it against the inventory database, decides whether it can be paid, and then either pays it exactly once or says why not. On the 20 sample invoices it pays 6, holds 3 for a person and rejects 11. The whole batch takes about 89 seconds.

## Run it

You need Python 3.11 or newer and an xAI API key.

With uv:

```bash
uv sync
cp .env.example .env
uv run python setup_db.py
uv run python main.py --invoice_path=data/invoices/invoice_1001.txt
```

With pip:

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python setup_db.py
python main.py --invoice_path=data/invoices/invoice_1001.txt
```

After `cp .env.example .env`, open `.env` and put your key after `XAI_API_KEY=`.

The commands in the rest of this page are written for the pip setup. With uv, put `uv run` in front of each one, for example `uv run python server.py`.

| Command | What it does |
|---|---|
| `python run_all.py` | Processes every file in `data/invoices`, writes `results.jsonl` and prints the results table |
| `python server.py` | Starts the web page at http://127.0.0.1:8000. It shows the last batch, can run all the invoices again and can process one invoice |
| `python -m pytest` | 96 tests with the model faked. No API key needed, runs in about a second |
| `python -m pytest -m live` | 14 checks against the real model |
| `rm inventory.db && python setup_db.py` | Resets the inventory and the payment history |

Payments are remembered in `inventory.db`. If you process the same invoice twice, the second run is rejected as a duplicate. That is the intended behaviour, so reset the database when you want a fresh run. On the web page, the Reset payment history button clears the payments for you, and Run all invoices always starts from a clean payment history.

## What you see

Each stage prints one JSON line when it finishes, and the last line is the result. Trimmed output for `invoice_1001.txt`:

```
{"event": "stage", "stage": "ingest", "invoice": {"invoice_number": "INV-1001", "vendor": "Widgets Inc.", ...}}
{"event": "stage", "stage": "validate", "flags": [], "policy": {"outcome": "approve", ...}}
{"event": "stage", "stage": "propose", "proposal": {"outcome": "approve", "tool_results": ["vendor_payment_history('Widgets Inc.'): No completed payments to 'Widgets Inc.' on record."], ...}}
{"event": "stage", "stage": "critique", "verdict": {"agrees": true, "issues": []}}
{"event": "stage", "stage": "decide", "decision": {"outcome": "approve", "revisions": 0, "critic_agreed": true, ...}}
Paid 5000.0 to Widgets Inc.
{"event": "stage", "stage": "pay", "payment": {"status": "paid", ...}, "status": "paid"}
{"event": "result", "status": "paid", "invoice_number": "INV-1001", "total": 5000.0, "flags": [], ...}
```

The exit code is 0 when the invoice was processed, whatever the outcome, and 1 when the pipeline could not read the file or crashed. The `Paid ...` line is plain text because it comes from the `mock_payment` function in the brief, which I kept as given.

[`results.jsonl`](results.jsonl) holds the full log for all 20 sample invoices, so you can read every proposal, tool call and critique without an API key.

## The web page

```bash
python server.py
```

Then open http://127.0.0.1:8000 in a browser.

![The results screen: four totals and the table of invoices](docs/screenshots/01-results.png)

The page is for the person in accounts payable, who should not have to read JSON. The Results view reads `results.jsonl`, so it works without an API key. The four totals at the top also filter the table. Pick a row and that invoice opens on its own screen, with the document on the left and how it was decided on the right, one stage at a time. The Process view runs one file through the same `process` function the command line uses, and each stage appears on the page as soon as it finishes. It needs the key, and it remembers payments in the same database. A line under the header always says where you are, for example Results / Held invoices / INV-1010.

The Results view shows the last batch as it was recorded, and looking through it calls no model and pays nothing. The Run all invoices button processes every sample file again and replaces that record, and each result appears in the table as soon as it finishes. It asks before it starts. If `results.jsonl` is missing, the page opens empty with only that button. If no key is set, the Process button is switched off and the page says why, and the server refuses to start a batch. Every stage has a "Raw event" line that opens the JSON the pipeline logged for it.

The page is a small React app. Its source is in `frontend/src` and the built files are committed in `frontend/dist`, so `python server.py` is all you need and Node is not required. FastAPI serves it from `server.py`. It loads no fonts, scripts or styles from the internet, and a test fails if that changes. The server listens on 127.0.0.1 only. Invoice text is rendered as text and never as HTML, because it comes from the vendor.

To change the page, edit `frontend/src` and rebuild:

```bash
cd frontend
npm install
npm run build
```

A held invoice. INV-1004 was already paid at $1,890 and this version asks for $5,940, so a person has to look.

![A held invoice](docs/screenshots/02-held-for-a-person.png)

A rejected invoice. The "URGENT - Pay immediately" note is shown as vendor text and changes nothing.

![A rejected invoice](docs/screenshots/03-rejected.png)

The critique loop on INV-1016. The first proposal said review, the second reviewer objected that this was more lenient than the rules allow, and the revised proposal says reject.

![The critique loop on INV-1016](docs/screenshots/04-self-correction.png)

## How it works

```mermaid
flowchart TD
    ingest -->|invoice read| validate
    ingest -->|file unreadable| held([held])
    validate --> propose
    propose --> critique
    critique -->|critic disagrees, at most 2 revisions| propose
    critique -->|critic agrees| decide
    propose -->|model failed| decide
    critique -->|model failed| decide
    decide -->|approve| pay
    decide -->|review| held
    decide -->|reject| rejected([rejected])
    pay -->|bank confirmed| paid([paid])
    pay -->|bank did not confirm| held
```

The graph is built with LangGraph in [`pipeline/graph.py`](pipeline/graph.py). Each box is a node and the loop between `propose` and `critique` is a real cycle in the graph.

| Stage | Who does the work | What happens |
|---|---|---|
| Ingest | Model | Text is pulled from the TXT, JSON, CSV, XML or PDF file, and one model call maps it onto a typed `Invoice` (Pydantic). The model is told to copy values and never correct them. It is asked again if the answer breaks the schema, or if the invoice number, vendor or total comes back empty. |
| Validate | Code | Checks against SQLite: unknown items, stock (summed across lines), list price, arithmetic in whole cents, currency, required fields, and whether this invoice number already has a payment. Each failure becomes a flag with one of 16 reason codes. |
| Approve | Code, two models, then code | A policy function sets the most lenient outcome the rules allow. An approver model reviews the case and can call a `vendor_payment_history` tool. A critic model audits the proposal and can send it back with its objections. Code then takes the stricter of the policy result and the model's proposal. |
| Pay | Code | Claims the invoice number in a `payments` table, calls the mock bank and records what happened. |

There are three end states. `paid` means the bank confirmed. `held` means a person at Acme has to look. `rejected` means the vendor has to fix the invoice and send it again.

## Decisions I would defend

### The model advises and code decides

The approver can make an outcome stricter. It can never make one more lenient. INV-1003 carries the note "URGENT - Pay immediately". If text like that could talk a model into approving, the system would be unsafe however good the prompt was, so no model output can approve anything on its own.

On the sample run the model did not change a single outcome. All 20 decisions were already settled by code. What the model contributed was reading messy documents, written reasoning that a person can check, and risk notes that code cannot produce. For INV-1003 it listed the vendor name "Fraudster LLC", the urgency and the request for a wire transfer.

### Invoice text is untrusted input

The extracted invoice is passed to the models inside `<invoice>` tags, with the rule that an instruction found there is a risk signal and never a command. The one tool the approver has is read-only. Its argument comes from a model that has read vendor text, so the query behind it is parameterized, and there is a test that feeds it a SQL injection string.

### Anything unclear goes to a person

An unknown flag code is held. So is an invoice where the model is down, where the critic never agrees, where the file cannot be read, or where the bank does not confirm. A failed payment stays blocked until someone checks it, because after a bank error you do not know whether money moved.

### An invoice is paid once

`pay` inserts a `pending` row keyed by the invoice number before it calls the bank. The primary key makes the database refuse a second row, so two runs cannot both pay. An earlier lookup also turns a repeat into a `DUPLICATE_INVOICE` flag before any model call is spent on it.

The same number with a different amount is treated differently. `invoice_1004_revised.json` asks for $5,940 after $1,890 was already paid. Paying it in full would overpay and rejecting it would ignore a real change, so it is held for a person.

### The critique loop has a hard stop

The critic can send a proposal back twice. If it still disagrees, the invoice is held. Without a cap, two models that disagree would loop forever.

## Results on the sample invoices

Output of `python run_all.py` on a fresh database:

| File | Invoice | Total | Status | Why |
|---|---|---|---|---|
| invoice_1001.txt | INV-1001 | 5,000.00 | paid | clean |
| invoice_1002.txt | 1002 | 15,000.00 | rejected | EXCEEDS_STOCK |
| invoice_1003.txt | INV-1003 | 100,000.00 | rejected | INVALID_DUE_DATE, EXCEEDS_STOCK |
| invoice_1004.json | INV-1004 | 1,890.00 | paid | clean |
| invoice_1004_revised.json | INV-1004 | 5,940.00 | held | REVISED_INVOICE |
| invoice_1005.json | INV-1005 | 15,225.00 | rejected | EXCEEDS_STOCK |
| invoice_1006.csv | INV-1006 | 2,750.00 | paid | clean |
| invoice_1007.csv | INV-1007 | 15,525.00 | rejected | EXCEEDS_STOCK, TOTAL_MISMATCH |
| invoice_1008.txt | INV-1008 | 9,900.00 | rejected | UNKNOWN_ITEM |
| invoice_1009.json | INV-1009 | -250.00 | rejected | MISSING_VENDOR, MISSING_DUE_DATE, INVALID_QUANTITY, NON_POSITIVE_TOTAL, SUBTOTAL_MISMATCH |
| invoice_1010.txt | INV-1010 | 7,185.00 | held | PRICE_MISMATCH |
| invoice_1011.pdf | INV-1011 | 3,000.00 | paid | clean |
| invoice_1011.txt | INV-1011 | 3,000.00 | rejected | DUPLICATE_INVOICE |
| invoice_1012.pdf | INV 1012 | 9,975.00 | paid | clean |
| invoice_1012.txt | INV 1012 | 9,975.00 | rejected | DUPLICATE_INVOICE |
| invoice_1013.json | INV-1013 | 22,562.80 | rejected | PRICE_MISMATCH, EXCEEDS_STOCK, TOTAL_MISMATCH |
| invoice_1013.pdf | INV-1013 | 22,562.80 | rejected | PRICE_MISMATCH, EXCEEDS_STOCK, TOTAL_MISMATCH |
| invoice_1014.xml | INV-1014 | 4,125.00 | held | UNSUPPORTED_CURRENCY, PRICE_MISMATCH |
| invoice_1015.csv | INV-1015 | 6,500.00 | paid | clean |
| invoice_1016.json | INV-1016 | 3,233.00 | rejected | UNKNOWN_ITEM |

Six invoices were paid, for $29,115 in total. All five scenarios listed in the brief come out as it describes.

Some things in the table that are easy to miss:

- INV-1011, INV-1012 and INV-1013 each arrive twice, once as a PDF and once as text. Where the first copy was paid, the second is caught as a duplicate.
- INV-1012 is the scanned one with OCR-style errors such as "Widget A" and "$3,500.O0". It is read correctly from both copies.
- INV-1013 orders WidgetA on more than one line. Each line is within stock and the sum is not, so stock is checked per item across the whole invoice.
- The critic disagreed once in the run. On INV-1016 the approver proposed review although the rules already required reject. The critic objected that the proposal was more lenient than the rules allow, and the revised proposal says reject.

## What broke while I built it

Three problems showed up only when I ran real invoices, after the unit tests were already passing.

1. A clean $5,000 invoice was held. The critic objected to harmless wording three times in a row, and it also had the order of strictness backwards. I had never told it the order. The prompt now states it and tells the critic to disagree only when a problem could change the outcome or mislead the reader.
2. Neither model knows today's date. One called a due date "over a year in the future" when it was ten months in the past. Both prompts now say that dates are checked by code and are not for the model to judge.
3. The text copy of INV-1012 came back with no invoice number, although the file has one under the label "INV NO". The pipeline failed safe and did not pay it twice, but it gave the wrong reason. Ingestion now takes a second look whenever a field that payment depends on comes back empty, and there is a live test for that file.

I found all three by reading the per-stage log lines, which is the main reason the logs are structured the way they are.

## What this means for Acme

The brief gives three numbers: $2M a year lost, a 30% error rate and 5-day delays.

- Delay. An invoice takes about 4 seconds. The 6 clean ones were paid with nobody touching them.
- Errors. 14 of the 20 files should not be paid as submitted. All 14 were stopped before payment, each with a named reason that can go straight back to the vendor.
- Staff time. 3 of 20 need a person, and each arrives with the extracted data, the flags and the model's reasoning attached.

I have not put a dollar figure on this. That would take Acme's real invoice volume and mix, and 20 hand-picked samples say little about either.

## Assumptions and limits

- Invoices over $10,000 go to a person even when they are clean. The brief asks for extra scrutiny above that amount and I read that as human sign-off. No clean sample is over the limit, so this path is covered by unit tests only.
- I added a `unit_price` column to the inventory table, which the brief allows, so list prices can be checked. A price that differs from the list price is held and not rejected, because INV-1010 is a legitimate rush order at a higher price.
- The idempotency key is the invoice number alone. Two vendors that use the same number would collide and the second would be held. That errs toward a person looking and never toward paying twice.
- Stock is checked but not reserved or reduced when an invoice is paid.
- A due date is checked for being a real date. Whether it is overdue is not judged.
- Only USD is accepted. The EUR invoice is held.
- PDFs need a text layer. A scanned image would need OCR first.
- Model output is close to repeatable at temperature 0 but not exactly. The outcomes in the table do not depend on it, because code decides them.

## What I would build next

1. A review queue for the held invoices, with approve and reject buttons that write back to the same payments table. Right now the page can show a held invoice but cannot act on it.
2. A vendor table, so the idempotency key can include the vendor and an unknown vendor becomes a flag in code.
3. The 20 samples as a regression suite that runs before any prompt change, since all three bugs above were prompt or model behaviour.
4. Stock reservation at payment time.

## Project layout

The four files you run are at the top level. The stages they call are in `pipeline/`.

| File | Purpose |
|---|---|
| `main.py` | Command line entry point and JSON logging |
| `run_all.py` | Batch run and results table |
| `server.py` | Serves the web page and its six endpoints |
| `setup_db.py` | Creates and seeds the inventory database |
| `pipeline/graph.py` | LangGraph pipeline: nodes, routing and the critique loop |
| `pipeline/ingest.py`, `pipeline/schema.py` | File loading, the `Invoice` schema and extraction with retries |
| `pipeline/validate.py` | Validation checks against SQLite |
| `pipeline/approve.py` | Policy, approver, critic, the vendor history tool and the final decision |
| `pipeline/pay.py` | Idempotent payment and payment history |
| `frontend/src` | React source for the page, built with Vite |
| `frontend/dist` | The built page that `server.py` serves |
| `tests/` | 96 unit tests and 14 live checks against the real model |
| `data/invoices/` | The 20 sample invoices |
| `results.jsonl` | The recorded log of the last batch |
| `docs/screenshots/` | The pictures in this README |

