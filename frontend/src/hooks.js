// The page's changing data: the address, the recorded batch, a live run of one invoice, and a run of all of them.

import { useCallback, useEffect, useState } from "react";

import { getJson, processInvoice, runAllInvoices } from "./api.js";
import { nextStage } from "./components/stages.jsx";

const UNREACHABLE = "The server did not answer. Check that it is running, then try again.";

const readHash = () => decodeURIComponent(location.hash.slice(1));

// The part of the address after #. It says which screen to show: nothing is the list, "process" is
// the Process view, and a file name such as "invoice_1003.txt" is that invoice, so a case can be
// sent to someone as a link and the browser's Back button works.
export function useHash() {
  const [hash, setHash] = useState(readHash);
  useEffect(() => {
    const update = () => setHash(readHash());
    window.addEventListener("hashchange", update);
    return () => window.removeEventListener("hashchange", update);
  }, []);
  return hash;
}

// The recorded batch from results.jsonl. status is "loading", "ready", "empty" or "failed".
export function useBatch() {
  const [batch, setBatch] = useState({ status: "loading", invoices: [], totals: null });
  // quiet keeps what is on screen while the new answer is fetched. A batch run uses it after each invoice.
  const load = useCallback(async (quiet = false) => {
    if (!quiet) setBatch({ status: "loading", invoices: [], totals: null });
    try {
      const body = await getJson("/api/results");
      setBatch({ status: body.invoices.length ? "ready" : "empty", ...body });
    } catch {
      setBatch({ status: "failed", invoices: [], totals: null });
    }
  }, []);
  useEffect(() => {
    load();
  }, [load]);
  return [batch, load];
}

// One live run. phase is "working", then the final status ("paid", "held", "rejected") or "failed".
// While it works, records grows by one per stage and working names the stage running now.
export function useRun() {
  const [run, setRun] = useState(null);

  async function start(file) {
    const records = [];
    const started = Date.now();
    setRun({ file, phase: "working", records: [], working: "ingest", started });
    try {
      for await (const record of processInvoice(file)) {
        records.push(record);
        if (record.event !== "result") setRun({ file, phase: "working", records: [...records], working: nextStage(record), started });
      }
      const result = records.find((record) => record.event === "result");
      if (!result) throw new Error("The run stopped before it reached a result. The terminal running the server shows why.");
      setRun({ file, phase: result.status, records: [...records] });
    } catch (error) {
      // fetch and the stream reader both throw TypeError when the server cannot be reached.
      const reason = error instanceof TypeError ? UNREACHABLE : error.message;
      setRun({ file, phase: "failed", records: [...records], error: reason });
    }
  }

  return { run, start, clear: () => setRun(null) };
}

// A run of every sample invoice. progress is null when none is running, { done, total, started }
// while one works, and { error } when it stopped early. reload fetches the results again, which
// the server rewrites as it goes, so the table fills in one invoice at a time.
export function useBatchRun(reload) {
  const [progress, setProgress] = useState(null);

  async function start() {
    const started = Date.now();
    let done = 0;
    try {
      const total = (await getJson("/api/files")).length;
      setProgress({ done, total, started });
      let first = true;
      for await (const record of runAllInvoices()) {
        // By the first line the server has emptied the old results, so the screen is emptied too.
        if (first) await reload(true);
        first = false;
        if (record.event !== "result") continue;
        done += 1;
        setProgress({ done, total, started });
        await reload(true);
      }
      if (done < total) throw new Error(`The batch stopped after ${done} of ${total} invoices. The terminal running the server shows why.`);
      setProgress(null);
    } catch (error) {
      setProgress({ error: error instanceof TypeError ? UNREACHABLE : error.message });
      await reload(true);
    }
  }

  return { progress, start, dismiss: () => setProgress(null) };
}
