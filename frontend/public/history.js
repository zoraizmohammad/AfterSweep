const field = name => document.querySelector(`#history-${name}`);
const drawer = field("dialog");
const events = field("events");
const message = field("message");
const more = field("more");
const retry = field("retry");
const labels = { PENDING: "Pending", RUNNING: "Running", COMPLETED: "Completed", FAILED: "Failed" };

let opener;
let request;

function setStatus(node, value) {
  if (!Object.hasOwn(labels, value)) throw new Error();
  node.dataset.status = value;
  node.textContent = labels[value];
}

function setTime(node, value) {
  if (typeof value !== "string" || !Number.isFinite(Date.parse(value))) throw new Error();
  node.dateTime = node.title = value;
  node.textContent = new Date(value).toISOString().slice(0, 19).replace("T", " ") + " UTC";
}

function eventRow(event) {
  if (!Number.isSafeInteger(event.id) || event.id < 1) throw new Error();
  const row = field("event").content.firstElementChild.cloneNode(true);
  row.dataset.id = event.id;
  row.querySelector(".event-id").textContent = `Event #${event.id}`;
  setStatus(row.querySelector(".status"), event.status_type);
  setTime(row.querySelector("time"), event.timestamp);
  return row;
}

function offerReload(id, text) {
  message.textContent = text;
  retry.textContent = "Reload history";
  retry.hidden = false;
  retry.onclick = () => load(id);
}

async function load(id, cursor = null) {
  request?.abort();
  const active = new AbortController();
  request = active;
  more.hidden = retry.hidden = true;
  message.textContent = cursor ? "Loading older events…" : "Loading history…";
  if (!cursor) {
    drawer.scrollTop = 0;
    field("details").hidden = true;
    events.replaceChildren();
  }

  try {
    const query = cursor ? "?" + new URLSearchParams({ cursor }) : "";
    const response = await fetch(`/api/jobs/${id}/history/${query}`, {
      signal: AbortSignal.any([active.signal, AbortSignal.timeout(15000)]),
      cache: "no-store",
    });
    if (request !== active) return;
    if (response.status === 404) {
      field("details").hidden = true;
      message.textContent = "This job no longer exists. Its history is unavailable.";
      return;
    }
    if (cursor && response.status === 400) {
      offerReload(id, "The page link expired. Reload to see the latest events.");
      return;
    }
    if (!response.ok) throw new Error();
    const { job, results, next_cursor } = await response.json();
    if (request !== active) return;
    if (job.id !== id || typeof job.name !== "string" ||
        !Array.isArray(results) || !results.length || results.length > 25 ||
        !(next_cursor === null || (typeof next_cursor === "string" && next_cursor.length))) {
      throw new Error();
    }
    // A write between pages can move the newest event. Don't mix snapshots.
    if (cursor && field("updated").dateTime !== job.updated_at) {
      offerReload(id, "This job changed. Reload to see its latest history.");
      return;
    }
    const rows = results.map(eventRow);
    if (!cursor) {
      field("name").textContent = job.name;
      setStatus(field("status"), job.current_status);
      setTime(field("created"), job.created_at);
      setTime(field("updated"), job.updated_at);
      field("details").hidden = false;
    }
    events.append(...rows);
    message.textContent = next_cursor ? "" : "Start of recorded history";
    more.hidden = !next_cursor;
    more.onclick = () => load(id, next_cursor);
    if (cursor) {
      rows[0].focus({ preventScroll: true });
      rows[0].scrollIntoView({ block: "nearest" });
    }
  } catch {
    if (request !== active) return;
    message.textContent = "Couldn’t load history. Check your connection and try again.";
    retry.textContent = "Try again";
    retry.hidden = false;
    retry.onclick = () => load(id, cursor);
  }
}

field("close").onclick = () => drawer.close();
drawer.addEventListener("close", () => {
  if (drawer.open) return;
  request?.abort();
  request = null;
  (opener.isConnected ? opener : document.querySelector("#refresh")).focus();
});

export function bindHistory(button, jobId, label) {
  button.title = "View status history";
  button.setAttribute("aria-label", label ?? `View status history for job #${jobId} · ${button.textContent}`);
  button.addEventListener("click", () => {
    opener = button;
    field("id").textContent = `#${jobId}`;
    drawer.showModal();
    load(jobId);
  });
}
