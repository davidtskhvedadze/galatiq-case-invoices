// Every call the page makes goes to the Python server on this machine.

export async function getJson(path) {
  const response = await fetch(path);
  if (!response.ok) throw new Error(`The server answered ${response.status}.`);
  return response.json();
}

const post = (path, body) => fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

// The server sends one JSON line per stage as soon as that stage finishes, so this yields each
// record while the run is still going.
async function* postStream(path, body) {
  const response = await post(path, body);
  if (!response.ok) throw new Error((await response.json()).detail || `The server answered ${response.status}.`);
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let rest = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) return;
    const lines = (rest + value).split("\n");
    rest = lines.pop(); // the last piece may be half a line, so it waits for the next chunk
    for (const line of lines) if (line) yield JSON.parse(line);
  }
}

// Runs one invoice through the pipeline.
export const processInvoice = (file) => postStream("/api/process", { file });

// Runs every sample invoice from a clean payment history. The server replaces results.jsonl as it goes.
export const runAllInvoices = () => postStream("/api/run-all", { confirm: true });

// Forgets the remembered payments, so a sample invoice can be paid again. Answers with how many there were.
export async function resetPayments() {
  const response = await post("/api/reset", { confirm: true });
  if (!response.ok) throw new Error(`The server answered ${response.status}.`);
  return (await response.json()).cleared;
}
