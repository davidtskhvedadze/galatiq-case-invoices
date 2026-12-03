// The whole page. Everything that came from an invoice is untrusted vendor text: it is only ever
// rendered as a React child, which React escapes, and dangerouslySetInnerHTML is never used, so an
// invoice cannot inject markup into the page.

import { useEffect, useRef, useState } from "react";

import Crumbs from "./components/Crumbs.jsx";
import InvoicePage from "./components/InvoicePage.jsx";
import ProcessView from "./components/ProcessView.jsx";
import ResultsList, { groupName } from "./components/ResultsList.jsx";
import { OUTCOME, resultOf } from "./format.js";
import { Spinner } from "./components/Status.jsx";
import { Elapsed } from "./components/Story.jsx";
import { useBatch, useBatchRun, useHash, useRun } from "./hooks.js";

const go = (hash) => (location.hash = hash);

// Grey bars in the shape of the page, shown until the batch arrives.
function Skeleton() {
  const bars = (count, kind) => Array.from({ length: count }, (_, index) => <span key={index} className={`sk ${kind}`} />);
  return (
    <div aria-hidden="true">
      <div className="sk-head">
        {bars(1, "sk-title")}
        {bars(1, "sk-line")}
      </div>
      <div className="tiles">{bars(4, "sk-tile")}</div>
      <div className="card">
        {Array.from({ length: 8 }, (_, index) => (
          <div key={index} className="sk-row">
            {bars(5, "sk-line")}
          </div>
        ))}
      </div>
    </div>
  );
}

export default function App() {
  const hash = useHash();
  const [batch, reload] = useBatch();
  const { run, start, clear } = useRun();
  const all = useBatchRun(reload);
  const running = Boolean(all.progress) && !all.progress.error;
  const single = run?.phase === "working";
  const [filter, setFilter] = useState("all");
  const listScroll = useRef(0);

  const view = hash === "process" ? "process" : "results";
  const selected = view === "results" ? batch.invoices.find((invoice) => invoice.file === hash) : undefined;
  // A link can open an invoice that the current filter hides. Its neighbours are then all invoices.
  const group = selected && filter !== "all" && resultOf(selected).status !== filter ? "all" : filter;
  const rows = batch.invoices.filter((invoice) => group === "all" || resultOf(invoice).status === group);

  // Opening an invoice starts at its top. Going back returns to the row you came from.
  useEffect(() => {
    if (view === "results") window.scrollTo({ top: selected ? 0 : listScroll.current });
  }, [view, selected]);

  function openInvoice(file) {
    listScroll.current = window.scrollY;
    go(encodeURIComponent(file));
  }

  // Running everything replaces the recorded batch and spends model calls, so it asks first.
  function runAll() {
    const sure = window.confirm("Run all the sample invoices now? This clears the payment history, replaces the recorded results and calls the real model for every invoice. It takes a minute or two.");
    if (!sure) return;
    setFilter("all");
    all.start();
  }

  function crumbs() {
    if (view === "process") {
      if (!run) return [{ label: "Process an invoice" }, { label: "Choose a file" }];
      const working = run.phase === "working";
      const phase = working ? "Working" : run.phase === "failed" ? "Not processed" : OUTCOME[run.phase][0];
      return [{ label: "Process an invoice", go: working ? undefined : clear }, { label: run.file }, { label: phase }];
    }
    const top = {
      label: "Results",
      go: () => {
        setFilter("all");
        listScroll.current = 0;
        go("");
      },
    };
    if (batch.status !== "ready") return [top, { label: running ? "Running all invoices" : { loading: "Loading", empty: "No batch yet", failed: "Not loaded" }[batch.status] }];
    if (!selected) return [top, { label: groupName(group) }];
    return [top, { label: groupName(group), go: () => go("") }, { label: resultOf(selected).invoice_number || selected.file }];
  }

  return (
    <>
      {/* A plain #main link would change the address, which this page uses to pick the screen. */}
      <a
        className="skip"
        href="#main"
        onClick={(event) => {
          event.preventDefault();
          document.getElementById("main").focus();
        }}
      >
        Skip to the invoices
      </a>
      <header className="top">
        <div className="wrap top-row">
          <h1>Acme invoice processing</h1>
          <nav aria-label="Views">
            <button type="button" className="view-tab" aria-current={view === "results" ? "page" : "false"} onClick={() => go("")}>
              Results
            </button>
            <button type="button" className="view-tab" aria-current={view === "process" ? "page" : "false"} onClick={() => go("process")}>
              Process an invoice
            </button>
          </nav>
        </div>
      </header>
      <Crumbs trail={crumbs()} />

      <main id="main" className="wrap" tabIndex={-1}>
        <section aria-label="Results of the last batch" hidden={view !== "results"}>
          {batch.status === "loading" && (
            <>
              <p className="sr">Loading the last batch.</p>
              <Skeleton />
            </>
          )}
          {running && (
            <div className="progress batch-progress">
              <Spinner />
              <span role="status">
                Processing invoice {Math.min(all.progress.done + 1, all.progress.total)} of {all.progress.total}
              </span>
              <Elapsed since={all.progress.started} />
            </div>
          )}
          {all.progress?.error && (
            <div className="card empty batch-error" role="alert">
              <h2>The batch did not finish</h2>
              <p>{all.progress.error}</p>
              <button type="button" className="secondary" onClick={all.dismiss}>
                Dismiss
              </button>
            </div>
          )}
          {batch.status === "empty" && !running && (
            <div className="card empty">
              <h2>No batch has been run yet</h2>
              <p>Run all the sample invoices through the pipeline and watch each result arrive. To try one invoice first, open Process an invoice.</p>
              <button type="button" className="primary" onClick={runAll} disabled={single}>
                Run all invoices
              </button>
            </div>
          )}
          {batch.status === "failed" && (
            <div className="card empty" role="alert">
              <h2>The results could not be loaded</h2>
              <p>
                The server did not answer. Check that <code>python server.py</code> is still running, then try again.
              </p>
              <button type="button" className="secondary" onClick={reload}>
                Try again
              </button>
            </div>
          )}
          {batch.status === "ready" &&
            (selected ? (
              <InvoicePage invoice={selected} rows={rows} />
            ) : (
              <ResultsList invoices={batch.invoices} totals={batch.totals} filter={filter} onFilter={setFilter} rows={rows} onOpen={openInvoice} onProcess={() => go("process")} onRunAll={runAll} locked={running || single} />
            ))}
        </section>

        {/* The Process view stays mounted while hidden, so a run keeps going if you look at Results meanwhile. */}
        <section aria-label="Process an invoice" hidden={view !== "process"}>
          <ProcessView run={run} onStart={start} locked={running} />
        </section>
      </main>
    </>
  );
}
