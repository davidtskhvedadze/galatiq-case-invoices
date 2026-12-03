// One recorded invoice on its own screen, with a way on to its neighbours. The breadcrumbs lead back to the list.

import { Icon } from "./Status.jsx";
import Story from "./Story.jsx";

export default function InvoicePage({ invoice, rows }) {
  const at = rows.indexOf(invoice);

  // Previous and Next replace the address instead of adding to history, so the browser's Back
  // button still returns to the list.
  const step = (offset, kind, label) => {
    const target = rows[at + offset];
    return (
      <button type="button" className="secondary pager-step" disabled={!target} onClick={() => location.replace(`#${encodeURIComponent(target.file)}`)}>
        <Icon kind={kind} />
        <span className="sr">{label}</span>
      </button>
    );
  };

  return (
    // The key makes React start a fresh Story for each invoice, so open "Raw event" boxes do not carry over.
    <Story
      key={invoice.file}
      file={invoice.file}
      records={invoice.records}
      aside={
        <div className="pager">
          <span>
            {at + 1} of {rows.length}
          </span>
          {step(-1, "back", "Previous invoice")}
          {step(1, "next", "Next invoice")}
        </div>
      }
    />
  );
}
