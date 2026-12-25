import { bindActions, setupActions } from "./actions.js";
import { refreshHandoff } from "./handoff.js";
import { bindHistory } from "./history.js";

const refresh = document.querySelector("#refresh");
const outcome = document.querySelector("#outcome");
const lastRefresh = document.querySelector("#last-refresh");
const feedback = document.querySelector("#feedback");
const table = document.querySelector("#jobs");
const rows = document.querySelector("#rows");
const template = document.querySelector("#job-row");
const empty = document.querySelector("#empty");
const size = document.querySelector("#page-size");
const previous = document.querySelector("#previous");
const next = document.querySelector("#next");
const pageInfo = document.querySelector("#page-info");

const statuses = { PENDING: "Pending", RUNNING: "Running", COMPLETED: "Completed", FAILED: "Failed" };
const timestamp = new Intl.DateTimeFormat("en-GB", {
  dateStyle: "medium", timeStyle: "medium", timeZone: "UTC",
});

// Keep only the cursor that starts each visited page, never a cache of job records.
let cursors = [null];
let nextCursor = null;
let activeRequest = null;

function jobRow(job) {
  if (!Number.isSafeInteger(job.id) || job.id < 1 || typeof job.name !== "string" ||
      !Object.hasOwn(statuses, job.current_status)) {
    throw new Error("Invalid job");
  }
  const row = template.content.firstElementChild.cloneNode(true);
  row.dataset.id = job.id;
  row.querySelector(".id").textContent = `#${job.id}`;
  row.querySelector(".name").textContent = job.name;
  bindHistory(row.querySelector(".history-trigger"), job.id);
  const badge = row.querySelector(".status");
  badge.dataset.status = job.current_status;
  badge.textContent = statuses[job.current_status];
  bindActions(row, job);
  for (const field of ["created", "updated"]) {
    const time = row.querySelector(`.${field}`);
    const value = job[`${field}_at`];
    if (typeof value !== "string") throw new Error("Invalid timestamp");
    time.dateTime = value;
    time.textContent = timestamp.format(new Date(value));
  }
  return row;
}

function message(text, error = false) {
  feedback.textContent = text;
  feedback.classList.toggle("error", error);
  feedback.hidden = !text;
}

function setBusy(busy) {
  table.setAttribute("aria-busy", String(busy));
  refresh.disabled = busy;
  previous.disabled = busy || cursors.length === 1;
  next.disabled = busy || !nextCursor;
}

function unavailable() {
  const reason = navigator.onLine ? "Couldn’t load jobs." : "You’re offline.";
  const stale = lastRefresh.textContent ? " Showing stale data." : "";
  message(reason + stale + " Try refreshing.", true);
  if (!stale) empty.textContent = "Job data unavailable";
  feedback.scrollIntoView({ block: "nearest" });
  setBusy(false);
}

async function loadPage(target = cursors, afterWrite = false) {
  if (!afterWrite) outcome.hidden = true;
  activeRequest?.abort();
  const request = new AbortController();
  activeRequest = request;
  const signal = AbortSignal.any([request.signal, AbortSignal.timeout(15000)]);
  const status = document.querySelector("[name=status]:checked").value;
  const limit = size.value === "50" ? 50 : 25;
  const params = new URLSearchParams({ limit });
  if (status) params.set("status", status);
  if (target.at(-1)) params.set("cursor", target.at(-1));

  const navigating = target !== cursors;
  setBusy(true);
  if (lastRefresh.textContent) {
    message(navigating ? "Loading page…" : "Refreshing…");
  } else {
    message("");
    empty.textContent = "Loading jobs…";
    empty.hidden = false;
  }

  try {
    const get = () => fetch(`/api/jobs/?${params}`, { cache: "no-store", signal });
    let response = await get();
    // Django can rotate the signing key on restart. Retry only once, without the cursor.
    const reset = response.status === 400 && params.has("cursor");
    if (reset) {
      params.delete("cursor");
      target = [null];
      response = await get();
    }
    if (!response.ok) throw new Error("Jobs unavailable");
    const { results, next_cursor } = await response.json();
    if (request !== activeRequest) return;
    if (!Array.isArray(results) || results.length > limit ||
        !(next_cursor === null || (typeof next_cursor === "string" && next_cursor.length))) {
      throw new Error("Invalid page");
    }

    // The last row can leave a filtered page after a change or deletion.
    // Step back at most once, even if other pages disappeared concurrently.
    if (afterWrite && !navigating && !results.length && target.length > 1) {
      return loadPage(target.slice(0, -1), true);
    }

    // Commit navigation and refresh time only after every row renders successfully.
    rows.replaceChildren(...results.map(jobRow));
    cursors = target;
    nextCursor = next_cursor;
    pageInfo.textContent = `Page ${cursors.length}`;
    lastRefresh.textContent = `Last refreshed ${new Date().toISOString().slice(11, 19)} UTC`;
    table.hidden = !results.length;
    empty.hidden = !table.hidden;
    const noMatches = status ? `No ${statuses[status].toLowerCase()} jobs` : "No jobs yet";
    empty.textContent = cursors.length > 1
      ? "No jobs on this page. Use Previous to go back."
      : noMatches;
    message(reset ? "Page link expired. Showing the first page." : "");
    setBusy(false);
    if (!afterWrite && (navigating || reset) && results.length) {
      table.focus({ preventScroll: true });
      (reset ? feedback : table).scrollIntoView({ block: "start" });
    }
  } catch {
    if (request === activeRequest) unavailable();
  }
}

// Keep the write result independent of the GET. A failed refresh must never
// make a confirmed change look like a failed submission.
function reconcile({ message, uncertain, createdStatus, historyJobId }) {
  const filter = document.querySelector("[name=status]:checked").value;
  const outside = createdStatus && filter && filter !== createdStatus;
  outcome.textContent = message + (outside ? " Outside the current filter." : "");
  if (historyJobId) {
    // A status change can remove the row from the active filter.
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = "View history";
    button.setAttribute("aria-haspopup", "dialog");
    bindHistory(button, historyJobId, `View history for job #${historyJobId}`);
    outcome.append(button);
  }
  outcome.classList.toggle("error", Boolean(uncertain));
  outcome.hidden = false;
  outcome.tabIndex = -1;
  outcome.focus({ preventScroll: true });
  outcome.scrollIntoView({ block: "nearest" });
  refreshHandoff();
  loadPage(createdStatus && !outside ? [null] : cursors, true);
}

function restart() {
  cursors = [null];
  nextCursor = null;
  lastRefresh.textContent = "";
  pageInfo.textContent = "";
  rows.replaceChildren();
  table.hidden = true;
  loadPage();
}

document.querySelectorAll("[name=status]").forEach(input => input.addEventListener("change", restart));
size.addEventListener("change", restart);
refresh.addEventListener("click", () => {
  refreshHandoff();
  loadPage();
});
previous.addEventListener("click", () => loadPage(cursors.slice(0, -1)));
next.addEventListener("click", () => loadPage([...cursors, nextCursor]));
window.addEventListener("offline", () => {
  activeRequest?.abort();
  activeRequest = null;
  unavailable();
});
setupActions(reconcile, statuses);
refreshHandoff();
restart();
