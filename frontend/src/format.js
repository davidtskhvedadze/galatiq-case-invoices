// Words and number formats shared by every screen.

export const OUTCOME = {
  paid: ["Paid", "Nobody needs to do anything."],
  held: ["Held", "A person at Acme needs to look at this one."],
  rejected: ["Rejected", "The vendor has to fix the invoice and send it again."],
};

// Final statuses and the reviewer's outcomes share three looks: fine, wait, stop.
export const KIND = { paid: "ok", approve: "ok", held: "hold", review: "hold", rejected: "stop", reject: "stop" };

const money = new Intl.NumberFormat("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
export const formatMoney = (value) => money.format(value);

export function amount(total, currency = "USD") {
  if (total === null || total === undefined) return "missing";
  return currency === "USD" ? `$${money.format(total)}` : `${money.format(total)} ${currency}`;
}

// "EXCEEDS_STOCK, TOTAL_MISMATCH" reads better to accounts payable staff as "Exceeds stock, total mismatch".
export function plain(reason) {
  const text = reason.replace(/[A-Z]+(_[A-Z]+)+/g, (code) => code.toLowerCase().replaceAll("_", " "));
  return text.charAt(0).toUpperCase() + text.slice(1);
}

// The last record of an invoice is always its result line.
export const resultOf = (invoice) => invoice.records[invoice.records.length - 1];
