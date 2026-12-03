// One entry per pipeline stage: how to name it, what to say while it runs, and how to show its log record.
// The record shapes are the JSON lines main.py writes, unchanged.

import { amount, formatMoney, plain } from "../format.js";
import { Status } from "./Status.jsx";

function DocumentBody({ record }) {
  if (!record.invoice) return <p className="note note-rejected">{record.error}</p>;
  const invoice = record.invoice;
  const facts = [
    ["Invoice", invoice.invoice_number || "missing"],
    ["Vendor", invoice.vendor || "missing"],
    ["Total", amount(invoice.total, invoice.currency)],
    ["Due", invoice.due_date || "missing"],
  ];
  return (
    <>
      <dl className="facts">
        {facts.map(([name, value]) => (
          <div key={name}>
            <dt>{name}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
      <table className="lines">
        <thead>
          <tr>
            <th scope="col">Item</th>
            <th scope="col" className="num">Qty</th>
            <th scope="col" className="num">Unit price</th>
          </tr>
        </thead>
        <tbody>
          {invoice.items.map((line, index) => (
            <tr key={index}>
              <td>{line.item}</td>
              <td className="num">{line.quantity}</td>
              <td className="num">{line.unit_price === null ? "missing" : formatMoney(line.unit_price)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {invoice.notes && (
        <p className="quoted">
          <span className="quoted-label">Written on the invoice</span>
          {invoice.notes}
        </p>
      )}
    </>
  );
}

function ChecksBody({ record }) {
  return (
    <>
      {record.flags.length > 0 && (
        <ul className="findings">
          {record.flags.map((flag, index) => (
            <li key={index}>
              <strong>{plain(flag.code)}</strong>
              <span>{flag.message}</span>
            </li>
          ))}
        </ul>
      )}
      <p>
        The rules allow at most <Status word={record.policy.outcome} />
      </p>
    </>
  );
}

// When the model cannot be reached, the stage has no answer and the invoice goes to a person.
const NoAnswer = ({ record }) => <p className="note note-rejected">The model did not answer ({record.model_error}). The invoice goes to a person.</p>;

const Bullets = ({ items }) => (
  <ul className="risks">
    {items.map((item, index) => (
      <li key={index}>{item}</li>
    ))}
  </ul>
);

function ProposalBody({ record }) {
  if (!record.proposal) return <NoAnswer record={record} />;
  const proposal = record.proposal;
  return (
    <>
      <p>{proposal.reasoning}</p>
      {proposal.concerns.length > 0 && <Bullets items={proposal.concerns} />}
      {proposal.tool_results.map((lookup, index) => (
        <p className="lookup" key={index}>
          <span className="quoted-label">Looked up</span>
          {lookup}
        </p>
      ))}
    </>
  );
}

function CritiqueBody({ record }) {
  if (!record.verdict) return <NoAnswer record={record} />;
  if (record.verdict.agrees) return <p>A second reviewer checked the proposal and agreed.</p>;
  return (
    <>
      <p>A second reviewer objected.</p>
      <Bullets items={record.verdict.issues} />
    </>
  );
}

const DecisionBody = ({ record }) => <Bullets items={record.decision.policy_reasons} />;

const PaymentBody = ({ record }) => <p className={record.payment.status === "paid" ? "note note-paid" : "note note-rejected"}>{record.payment.message}</p>;

// name: the short word on the stage line. title: the heading. doing: what to say while it runs.
// Body: the component that shows the record. tag: the one-glance result beside the heading.
export const STAGES = {
  ingest: { name: "Document", title: "What the document says", doing: "Reading the document", Body: DocumentBody, tag: (record) => (record.invoice ? "Read" : "Not read") },
  validate: {
    name: "Checks",
    title: "Inventory and payment checks",
    doing: "Checking inventory and payment history",
    Body: ChecksBody,
    tag: (record) => (record.flags.length === 0 ? "No problems" : record.flags.length === 1 ? "1 problem" : `${record.flags.length} problems`),
  },
  propose: { name: "Proposal", title: "Reviewer's proposal", doing: "The reviewer is writing a proposal", Body: ProposalBody, tag: (record) => (record.proposal ? <Status word={record.proposal.outcome} /> : "No answer") },
  critique: { name: "Review", title: "Second review", doing: "A second reviewer is checking the proposal", Body: CritiqueBody, tag: (record) => (!record.verdict ? "No answer" : record.verdict.agrees ? "Agreed" : "Objected") },
  decide: { name: "Decision", title: "Decision", doing: "Settling the final outcome", Body: DecisionBody, tag: (record) => <Status word={record.decision.outcome} /> },
  pay: { name: "Payment", title: "Payment", doing: "Sending the payment", Body: PaymentBody, tag: (record) => plain(record.payment.status) },
};

export const doing = (stage) => (stage ? STAGES[stage].doing : "Finishing up");

// Which stage runs after this record. A wrong guess only shows for a moment: the next record corrects it.
export function nextStage(record) {
  if (record.stage === "ingest") return record.invoice ? "validate" : null;
  if (record.stage === "validate") return "propose";
  if (record.stage === "propose") return record.proposal ? "critique" : "decide";
  if (record.stage === "critique") return !record.verdict || record.verdict.agrees ? "decide" : "propose";
  if (record.stage === "decide") return record.decision.outcome === "approve" ? "pay" : null;
  return null;
}
