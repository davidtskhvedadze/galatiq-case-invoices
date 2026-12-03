// The first screen: four totals that also filter the table, then every invoice in the batch.

import { Fragment } from "react";

import { amount, formatMoney, plain, resultOf } from "../format.js";
import { Icon, Status } from "./Status.jsx";

export const FILTERS = [
  ["all", "All invoices"],
  ["held", "Held"],
  ["paid", "Paid"],
  ["rejected", "Rejected"],
];

export const groupName = (filter) => (filter === "all" ? "All invoices" : `${FILTERS.find(([key]) => key === filter)[1]} invoices`);

export default function ResultsList({ invoices, totals, filter, onFilter, rows, onOpen, onProcess, onRunAll, locked }) {
  const count = { all: invoices.length, ...totals };
  const ran = new Date(invoices[0].records[0].time).toLocaleString([], { dateStyle: "medium", timeStyle: "short" });
  const note = {
    all: `Batch run ${ran}`,
    held: "Waiting for a person at Acme",
    paid: `${amount(totals.amount_paid)} paid out`,
    rejected: "Sent back to the vendor",
  };
  const shown = `${groupName(filter)}, ${rows.length === 1 ? "1 invoice" : `${rows.length} invoices`}`;

  return (
    <>
      <div className="page-head">
        <div>
          <h2>Invoice results</h2>
          <p className="recorded">The last batch, recorded in results.jsonl. Looking through it calls no model and pays nothing.</p>
        </div>
        <div className="actions">
          <button type="button" className="secondary" onClick={onRunAll} disabled={locked}>
            Run all invoices
          </button>
          <button type="button" className="primary" onClick={onProcess}>
            Process an invoice
          </button>
        </div>
      </div>

      <div className="tiles" role="group" aria-label="Filter by status">
        {FILTERS.map(([key, label]) => (
          <button key={key} type="button" className="tile" aria-pressed={filter === key} onClick={() => onFilter(key)}>
            <span className="tile-label">{label}</span>
            <span className="tile-count">{count[key]}</span>
            <span className="tile-note">{note[key]}</span>
          </button>
        ))}
      </div>

      {/* The pressed total above already says which invoices are listed, so the table needs no second title. */}
      <section className="card table-card" aria-label={groupName(filter)}>
        <div className="table-wrap">
          <table className="invoices">
            <caption className="sr">{shown}</caption>
            <thead>
              <tr>
                <th scope="col">Invoice</th>
                <th scope="col">Vendor</th>
                <th scope="col" className="num">Total</th>
                <th scope="col">Status</th>
                <th scope="col">Reason</th>
                <th scope="col" className="go">
                  <span className="sr">Open</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {rows.length === 0 && (
                <tr>
                  <td colSpan={6} className="none">
                    No {filter} invoices in this batch.
                  </td>
                </tr>
              )}
              {rows.map((invoice) => {
                const result = resultOf(invoice);
                // The whole row opens the invoice. The button inside it is what a keyboard reaches.
                return (
                  <tr key={invoice.file} className="row" onClick={() => onOpen(invoice.file)}>
                    <th scope="row">
                      <button type="button" className="row-open">
                        <span className="number">{result.invoice_number || "No number"}</span>
                        <span className="file">
                          {invoice.file.split("_").map((part, index) => (
                            <Fragment key={index}>
                              {index > 0 && <>_<wbr /></>}
                              {part}
                            </Fragment>
                          ))}
                        </span>
                      </button>
                    </th>
                    <td>{result.vendor || "Not read"}</td>
                    <td className="num">{result.total === null ? "" : formatMoney(result.total)}</td>
                    <td>
                      <Status word={result.status} />
                    </td>
                    <td className="why">
                      <span className="clamp" title={plain(invoice.why)}>
                        {plain(invoice.why)}
                      </span>
                    </td>
                    <td className="go">
                      <Icon kind="next" />
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>
    </>
  );
}
