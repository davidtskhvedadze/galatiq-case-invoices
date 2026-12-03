// One invoice from start to finish: the outcome, the stages it went through, the document on the
// left and the reasoning on the right. The Results view shows a finished one. The Process view
// shows one that is still running (live), and adds each stage as its record arrives.

import { useEffect, useState } from "react";

import { KIND, OUTCOME, plain } from "../format.js";
import { Icon, Spinner } from "./Status.jsx";
import { STAGES, doing } from "./stages.jsx";

// The outcome in one block: the word, what it means for the reader, and why.
function Verdict({ result }) {
  const [word, meaning] = OUTCOME[result.status];
  const why = plain([...new Set(result.flags)].join(", "));
  return (
    <div className={`verdict verdict-${KIND[result.status]}`}>
      <Icon kind={KIND[result.status]} />
      <p>
        <strong>{word}</strong>. {meaning}
      </p>
      {why && <p className="verdict-why">{why}.</p>}
    </div>
  );
}

// Seconds since the run started, counted on the page while the server works.
export function Elapsed({ since }) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);
  return <span className="elapsed">{Math.max(0, Math.round((now - since) / 1000))} s</span>;
}

// The stages as one line: which ran, which is running now, which were never reached.
function Trail({ reached, working, finished }) {
  const SPOKEN = { now: "in progress", done: "done", skipped: "not reached", todo: "not started" };
  return (
    <ol className="trail" aria-label="Stages">
      {Object.entries(STAGES).map(([key, stage]) => {
        const kind = key === working ? "now" : reached.has(key) ? "done" : finished ? "skipped" : "todo";
        return (
          <li key={key} className={`trail-${kind}`}>
            {kind === "now" ? <Spinner /> : kind === "done" ? <Icon kind="ok" /> : <span className="dot" aria-hidden="true" />}
            {stage.name}
            <span className="sr">, {SPOKEN[kind]}</span>
          </li>
        );
      })}
    </ol>
  );
}

// The log line behind a stage, exactly as the pipeline wrote it.
function RawEvent({ record }) {
  return (
    <details className="raw">
      <summary>Raw event, logged at {new Date(record.time).toLocaleTimeString()}</summary>
      <pre>{JSON.stringify(record, null, 2)}</pre>
    </details>
  );
}

// aside is shown beside the invoice number. The Results view puts its Previous and Next buttons there.
export default function Story({ file, records, live = false, working = null, started, aside }) {
  const result = records.find((record) => record.event === "result");
  const stages = records.filter((record) => STAGES[record.stage]);
  const read = stages.find((record) => record.stage === "ingest");
  const steps = stages.filter((record) => record.stage !== "ingest");
  const Document = STAGES.ingest.Body;

  return (
    <article className="story">
      <header className="card story-head">
        <div className="story-top">
          <div>
            <h2>{result?.invoice_number || read?.invoice?.invoice_number || file}</h2>
            <p className="story-file">{file}</p>
          </div>
          {aside}
        </div>
        {result && <Verdict result={result} />}
        {live && (
          <div className="progress">
            <Spinner />
            <span>{doing(working)}.</span>
            <Elapsed since={started} />
          </div>
        )}
        {result?.error && <p className="note note-rejected">{result.error}</p>}
        <Trail reached={new Set(stages.map((record) => record.stage))} working={live ? working : null} finished={Boolean(result)} />
      </header>

      <div className="story-grid">
        <section className="card document">
          <h3>
            <span>{STAGES.ingest.title}</span>
            {read && <span className="stage-tag">{STAGES.ingest.tag(read)}</span>}
          </h3>
          {read ? (
            <>
              <Document record={read} />
              <RawEvent record={read} />
            </>
          ) : (
            <p className="waiting">
              <Spinner />
              {STAGES.ingest.doing}
            </p>
          )}
        </section>

        <section className="card">
          <h3>How it was decided</h3>
          {steps.length === 0 && <p className="waiting">{live ? "Starts once the document is read." : "No later stage ran."}</p>}
          <ol className="steps">
            {steps.map((record, index) => {
              const { title, Body, tag } = STAGES[record.stage];
              // The reviewer can be sent back by the second review, so a proposal may appear more than once.
              const heading = record.stage === "propose" && record.revisions > 0 ? `Revised proposal ${record.revisions}` : title;
              return (
                <li key={index} className={live && index === steps.length - 1 ? "fresh" : undefined}>
                  <h4>
                    <span>{heading}</span>
                    <span className="stage-tag">{tag(record)}</span>
                  </h4>
                  <Body record={record} />
                  <RawEvent record={record} />
                </li>
              );
            })}
            {live && working !== "ingest" && (
              <li className="working">
                <h4>
                  <span>{doing(working)}</span>
                  <Spinner />
                </h4>
              </li>
            )}
          </ol>
        </section>
      </div>
    </article>
  );
}
