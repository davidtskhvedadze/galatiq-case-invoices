// Pick one sample invoice and run it through the real pipeline, watching each stage arrive.

import { useEffect, useState } from "react";

import { getJson, resetPayments } from "../api.js";
import { OUTCOME } from "../format.js";
import { Spinner } from "./Status.jsx";
import Story from "./Story.jsx";
import { doing } from "./stages.jsx";

export default function ProcessView({ run, onStart, locked }) {
  // setup.status is "loading", "ready" or "failed". live says whether the server has a model key.
  const [setup, setSetup] = useState({ status: "loading", files: [], live: false });
  const [chosen, setChosen] = useState("");
  const [cleared, setCleared] = useState("");

  useEffect(() => {
    Promise.all([getJson("/api/files"), getJson("/api/status")])
      .then(([files, status]) => setSetup({ status: "ready", files, live: status.live }))
      .catch(() => setSetup({ status: "failed", files: [], live: false }));
  }, []);

  const file = chosen || setup.files[0];
  const busy = run?.phase === "working";
  const finished = run && !busy && run.phase !== "failed";

  function submit(event) {
    event.preventDefault();
    setCleared("");
    onStart(file);
  }

  async function reset() {
    try {
      const count = await resetPayments();
      setCleared(count === 0 ? "There were no payments to clear." : count === 1 ? "Cleared 1 payment." : `Cleared ${count} payments.`);
    } catch {
      setCleared("The reset did not go through. Check that the server is running.");
    }
  }

  return (
    <>
      <div className="card run-card">
        <h2>Process an invoice</h2>
        <p className="lead">Pick a sample file and run it through the pipeline. Each stage appears below as soon as it finishes.</p>
        <form className="run-form" onSubmit={submit}>
          <div className="field">
            <label htmlFor="file">Invoice file</label>
            <select id="file" value={file || ""} onChange={(event) => setChosen(event.target.value)} disabled={busy || locked || setup.status !== "ready"}>
              {setup.status === "loading" && <option>Loading the files</option>}
              {setup.status === "failed" && <option>The files could not be loaded</option>}
              {setup.files.map((name) => (
                <option key={name} value={name}>
                  {name}
                </option>
              ))}
            </select>
          </div>
          <button type="submit" className="primary" disabled={busy || locked || !setup.live}>
            {busy ? (
              <>
                <Spinner />
                Processing
              </>
            ) : (
              "Process this invoice"
            )}
          </button>
        </form>
        {setup.status === "ready" && !setup.live && (
          <p className="hint off">Live processing is off: no XAI_API_KEY was found in .env. Add the key and restart the server. The Results view needs no key.</p>
        )}
        {locked && <p className="hint off">All invoices are being processed. Single runs are back when that batch is done.</p>}
        <div className="reset">
          <p className="hint">
            Payments are remembered, so an invoice that was already paid comes back as a rejected duplicate. Reset the payment history to pay the samples again. The Results view is not changed.
            <span className="reset-done" role="status">
              {cleared}
            </span>
          </p>
          <button type="button" className="secondary" onClick={reset} disabled={busy || locked}>
            Reset payment history
          </button>
        </div>
      </div>

      {/* Read aloud by screen readers as the run moves on. */}
      <p className="sr" role="status">
        {busy && `${run.file}: ${doing(run.working)}.`}
        {finished && `${run.file}: ${OUTCOME[run.phase].join(". ")}`}
      </p>

      {run && (
        <div className="run-result">
          {run.phase === "failed" && (
            <div className="card empty" role="alert">
              <h2>{run.file} was not processed</h2>
              <p>{run.error}</p>
            </div>
          )}
          {/* After a failure, the stages that did finish stay on screen under the message. */}
          {(run.phase !== "failed" || run.records.length > 0) && <Story file={run.file} records={run.records} live={busy} working={run.working} started={run.started} />}
        </div>
      )}
    </>
  );
}
