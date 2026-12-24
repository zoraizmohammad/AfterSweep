import { validReport } from "./report.js";
import { bindHistory } from "./history.js";

const field = name => document.querySelector(`#brief-${name}`);
let activeRequest;

function headline({ current, affected_jobs: affected, affected_now: { FAILED: open } }) {
  if (!Object.values(current).some(Boolean)) return "No jobs to report yet.";
  if (!affected) return "No jobs failed in the last 24 hours.";
  if (!open) return affected === 1
    ? "The affected job is no longer marked Failed."
    : "No affected jobs are still marked Failed.";
  if (affected === 1) return "1 job failed and still needs attention.";
  return `${open} of ${affected} affected jobs still ${open === 1 ? "needs" : "need"} attention.`;
}

function showTime(element, value, withZone = false) {
  // Keep the full UTC instant in the markup, including PostgreSQL microseconds.
  element.dateTime = value;
  element.title = value;
  element.textContent = value.slice(0, 19).replace("T", " ") + (withZone ? " UTC" : "");
}

function example(job) {
  const item = field("example").content.firstElementChild.cloneNode(true);
  item.querySelector(".example-id").textContent = `#${job.id}`;
  item.querySelector(".example-name").textContent = job.name;
  bindHistory(item.querySelector(".history-trigger"), job.id);
  showTime(item.querySelector("time"), job.status_timestamp, true);
  return item;
}

function render(report) {
  const { affected_now: outcomes, current, open_examples: examples } = report;
  showTime(field("start"), report.start);
  showTime(field("end"), report.end);
  field("lead").textContent = headline(report);
  field("events").textContent = report.failure_events;
  field("affected").textContent = report.affected_jobs;
  field("total").textContent = current.FAILED;
  for (const segment of field("strip").children) {
    const status = segment.dataset.outcome;
    const count = outcomes[status];
    field(status.toLowerCase()).textContent = count;
    segment.style.flexGrow = count;
    segment.hidden = count === 0;
  }
  field("strip").hidden = !report.affected_jobs;
  const older = current.FAILED - outcomes.FAILED;
  field("older").textContent = older ? `${older} failed before this window.` : "";
  field("caption").textContent = report.truncated
    ? `Still failed · Showing ${examples.length} of ${outcomes.FAILED}`
    : "Still failed from this window";
  field("caption").parentElement.hidden = !examples.length;
  field("examples").replaceChildren(...examples.map(example));
}

export async function refreshHandoff() {
  activeRequest?.abort();
  const request = new AbortController();
  activeRequest = request;
  const state = field("state");
  const data = field("data");
  state.classList.remove("error");
  state.hidden = false;
  state.textContent = data.hidden ? "Loading handoff…" : "Refreshing handoff…";
  try {
    const response = await fetch("/api/handoff/", {
      cache: "no-store",
      signal: AbortSignal.any([request.signal, AbortSignal.timeout(15000)]),
    });
    if (!response.ok) throw new Error();
    const report = await response.json();
    if (activeRequest !== request) return;
    if (!validReport(report)) throw new Error();
    render(report);
    data.hidden = false;
    state.hidden = true;
  } catch {
    if (activeRequest !== request) return;
    data.hidden = true;
    state.classList.add("error");
    state.textContent = "Morning handoff unavailable. Use Refresh to try again.";
  }
}
