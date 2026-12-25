import { sandbox } from "./sandbox.js";
import { renderTools } from "./tools.js";
import { renderEngineering } from "./engineering.js";
import { renderEvaluation } from "./evaluation.js";

const byId = id => document.getElementById(id);
const states = { FAILED: "Failed", RUNNING: "Running", COMPLETED: "Completed", PENDING: "Pending" };
const create = (tag, text, className) => {
  const node = document.createElement(tag);
  if (text != null) node.textContent = text;
  if (className) node.className = className;
  return node;
};

function utc(value) {
  const timestamp = create("time", value.slice(0, 19).replace("T", " "));
  timestamp.dateTime = timestamp.title = value;
  return timestamp;
}

function navigate() {
  const links = [...document.querySelectorAll(".masthead a")];
  const active = links.find(link => link.hash === location.hash) || links[0];
  for (const link of links) {
    byId(link.hash.slice(1)).hidden = link !== active;
    if (link === active) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  document.title = active.textContent + " · AfterSweep";
  window.scrollTo(0, 0);
}

function dashboard(data) {
  const changed = data.before.jobs.find(job => job.id === data.changedId);
  const twins = data.before.jobs.filter(job => job.name === changed.name);
  let store = sandbox(data.before);
  const find = id => store.sample.jobs.find(job => job.id === id);
  const pageSize = 8;
  let page = 0;
  let filter = "";
  const history = byId("history");
  history.querySelector(".close").onclick = () => history.close();

  function showHistory(id) {
    const job = find(id);
    byId("history-id").textContent = "#" + id;
    byId("history-name").textContent = job.name;
    byId("history-state").textContent = states[job.current_status] + " · Newest event first · UTC";
    const list = byId("history-events");
    list.replaceChildren();
    for (const event of store.sample.histories[id]) {
      const row = create("li");
      row.dataset.id = event.id;
      row.dataset.state = event.status_type;
      row.append(create("strong", states[event.status_type]), create("span", "Event #" + event.id), utc(event.timestamp));
      list.append(row);
    }
    const sameName = item => item.id !== id && item.name === job.name;
    const other = twins.find(item => sameName(item) && find(item.id)) || store.sample.jobs.find(sameName);
    const compare = byId("compare");
    compare.replaceChildren();
    if (other) {
      const button = create("button", "Compare with job #" + other.id);
      button.onclick = () => showHistory(other.id);
      compare.append(button);
    }
    if (!history.open) history.showModal();
    history.scrollTop = 0;
    history.querySelector(".close").focus();
  }

  function historyButton(job, label) {
    const button = create("button");
    button.dataset.id = job.id;
    button.setAttribute("aria-haspopup", "dialog");
    button.setAttribute("aria-label", "View history for job #" + job.id + " · " + label);
    button.append(create("bdi", label));
    button.onclick = () => showHistory(job.id);
    return button;
  }

  function renderRows() {
    const rows = byId("rows");
    rows.replaceChildren();
    const jobs = store.sample.jobs.filter(job => !filter || job.current_status === filter);
    byId("job-count").textContent = jobs.length;
    const pages = Math.ceil(jobs.length / pageSize);
    page = Math.max(0, Math.min(page, pages - 1));
    byId("pagination").hidden = pages <= 1;
    byId("previous").disabled = !page;
    byId("next").disabled = page + 1 >= pages;
    byId("page").textContent = "Page " + (page + 1) + " of " + pages;
    byId("empty").hidden = !!jobs.length;
    byId("empty").textContent = filter ? "No jobs match this status." : "No jobs yet. Create a job or reset the demo.";
    for (const job of jobs.slice(page * pageSize, (page + 1) * pageSize)) {
      const row = create("tr");
      row.dataset.id = job.id;
      const name = historyButton(job, job.name);
      name.className = "name";
      const status = create("span", states[job.current_status], "status");
      status.dataset.state = job.current_status;
      if (job.updated_at !== data.before.jobs.find(original => original.id === job.id)?.updated_at) {
        row.className = "changed";
      }
      const actions = create("div", null, "row-actions");
      for (const [kind, label] of [["status", "Change status"], ["delete", "Delete"]]) {
        const button = create("button", label, kind === "status" ? "change-status" : "delete-job");
        button.setAttribute("aria-label", label + " for job #" + job.id);
        button.setAttribute("aria-haspopup", "dialog");
        button.onclick = () => edit(kind, job);
        actions.append(button);
      }
      const contents = [
        name, create("span", "#" + job.id, "job-id"), status,
        utc(job.created_at), utc(job.updated_at), actions,
      ];
      for (const content of contents) {
        const cell = create("td");
        cell.append(content);
        row.append(cell);
      }
      rows.append(row);
    }
  }

  function render() {
    const { report } = store.sample;
    const { affected_jobs: affected, affected_now: now, current } = report;
    byId("window").replaceChildren(utc(report.start), " → ", utc(report.end));
    byId("lead").textContent = !store.sample.jobs.length ? "No jobs to report."
      : !affected ? "No failures in the last 24 hours."
      : !now.FAILED ? "No recently affected jobs are still failed."
      : now.FAILED === 1
      ? "1 affected job still needs attention."
      : now.FAILED + " of " + affected + " affected jobs still need attention.";
    byId("brief-events").textContent = report.failure_events;
    byId("brief-affected").textContent = affected;
    byId("event-label").textContent = report.failure_events === 1 ? " failure event across " : " failure events across ";
    byId("affected-label").textContent = affected === 1 ? " distinct job" : " distinct jobs";
    byId("brief-total").textContent = current.FAILED;
    const older = current.FAILED - now.FAILED;
    byId("older").textContent = older ? " · " + older + " failed before the window" : "";
    const strip = document.querySelector(".strip");
    const legend = document.querySelector(".legend");
    strip.replaceChildren();
    legend.replaceChildren();
    for (const [key, state] of Object.entries(states)) {
      const label = create("span");
      label.dataset.state = key;
      const count = create("strong", now[key]);
      count.id = "brief-" + key.toLowerCase();
      label.append(count, key === "FAILED" ? " still failed" : " " + state.toLowerCase());
      legend.append(label);
      const segment = create("span");
      segment.dataset.state = key;
      segment.hidden = !now[key];
      segment.style.flexGrow = now[key];
      strip.append(segment);
    }
    const examples = byId("brief-examples");
    examples.replaceChildren();
    for (const job of report.open_examples) {
      const button = historyButton(job, job.name);
      button.prepend(create("span", "#" + job.id, "job-id"));
      button.append(utc(job.status_timestamp), create("span", "↗", "arrow"));
      examples.append(button);
    }
    if (!now.FAILED) examples.append(create("p", "No recent failures remain open.", "dialog-note"));
    if (report.truncated) examples.append(create("p", "Showing 5 of " + now.FAILED + " unresolved jobs.", "dialog-note"));
    renderGuide();
    renderRows();
  }

  const guide = byId("guide");
  const guideRun = byId("guide-run");
  const startGuide = byId("start-guide");

  function renderGuide() {
    if (guide.hidden) return;
    const target = find(changed.id);
    const other = find(twins.find(job => job.id !== changed.id).id);
    const both = target && other;
    byId("guide-compare").hidden = !both;
    guideRun.hidden = !both || target.current_status === "RUNNING";
    byId("guide-summary").textContent = !both
      ? "Reset the demo to restore the two original jobs."
      : "In the original sample, #" + other.id + " completed after a failure. Job #" + target.id +
        " failed twice. That’s why five failure events affected only four jobs.";
    byId("guide-result").textContent = !both ? "" : guideRun.hidden
      ? "Job #" + target.id + " is Running. The new event changes its current status and preserves every earlier failure. Open its history to see the change."
      : "Mark job #" + target.id + " Running and watch what happens to the failure counts.";
    byId("twins").replaceChildren();
    if (both) byId("twins").append(historyButton(other, "#" + other.id), historyButton(target, "#" + target.id));
  }

  function toggleGuide(open) {
    byId("intro").hidden = open;
    guide.hidden = !open;
    renderGuide();
    (open ? byId("guide-close") : startGuide).focus();
  }

  byId("twin-name").textContent = changed.name;
  guideRun.textContent = "Mark #" + changed.id + " Running";
  startGuide.onclick = () => toggleGuide(true);
  byId("guide-close").onclick = () => toggleGuide(false);
  guideRun.onclick = () => {
    store.record(find(changed.id), "RUNNING");
    byId("feedback").textContent = "";
    render();
    byId("twins").lastChild.focus();
    byId("guide-result").scrollIntoView({ block: "nearest" });
  };

  function allJobs() {
    page = 0;
    filter = "";
    document.querySelector(".filters input").checked = true;
  }

  function feedback(message) {
    render();
    byId("feedback").textContent = message;
    byId("feedback").focus();
  }

  const field = byId("job-name");
  const select = byId("new-status");
  for (const [key, label] of Object.entries(states)) select.add(new Option(label, key));
  function readName() {
    // Match Django's whitespace rules and count Unicode code points, including emoji.
    const name = field.value.replace(/^[\p{White_Space}\u001c-\u001f]+|[\p{White_Space}\u001c-\u001f]+$/gu, "");
    byId("name-count").textContent = [...name].length + " / 120 characters after trimming";
    byId("name-error").textContent = "";
    field.removeAttribute("aria-invalid");
    return name;
  }
  field.oninput = readName;
  byId("new-job").onclick = () => edit("create");

  function edit(kind, job) {
    const dialog = byId(kind + "-dialog");
    if (kind === "create") {
      field.value = "";
      readName();
    } else {
      byId(kind + "-job").replaceChildren("#" + job.id + " · ", create("bdi", job.name), " · " + states[job.current_status]);
      select.value = job.current_status;
    }
    dialog.querySelector("button[type=button]").onclick = () => dialog.close();
    dialog.querySelector("form").onsubmit = event => {
      event.preventDefault();
      if (!dialog.open) return;
      let message;
      if (kind === "create") {
        const name = readName();
        if (!name || [...name].length > 120 || /[\0\ud800-\udfff]/u.test(name)) {
          byId("name-error").textContent = "Enter a job name of 1 to 120 characters.";
          field.setAttribute("aria-invalid", "true");
          field.focus();
          return;
        }
        const added = store.add(name);
        allJobs();
        message = "Created job #" + added.id + " as Pending.";
      } else if (kind === "status") {
        store.record(job, select.value);
        message = "Recorded " + states[select.value] + " for job #" + job.id + ".";
      } else {
        store.remove(job);
        message = "Deleted job #" + job.id + " and its history.";
      }
      dialog.close();
      feedback(message);
    };
    dialog.showModal();
  }

  for (const [key, name] of Object.entries({ "": "All", ...states })) {
    const label = create("label");
    const input = create("input");
    input.type = "radio";
    input.name = "status";
    input.value = key;
    input.checked = !key;
    input.onchange = () => { filter = key; page = 0; renderRows(); };
    label.append(input, create("span", name));
    document.querySelector(".filters").append(label);
  }
  for (const direction of ["previous", "next"]) {
    byId(direction).onclick = () => {
      page += direction === "next" ? 1 : -1;
      renderRows();
      byId("rows").querySelector(".name").focus();
    };
  }
  byId("reset").onclick = () => {
    store = sandbox(data.before);
    allJobs();
    guide.hidden = true;
    byId("intro").hidden = false;
    byId("feedback").textContent = "";
    render();
  };
  render();
}

try {
  const response = await fetch("./data.json");
  if (!response.ok) throw new Error();
  const data = await response.json();
  dashboard(data);
  renderTools(byId("explorer"), data);
  renderEngineering(byId("engineering"), data);
  renderEvaluation(byId("evaluation"), data);
  byId("loading").hidden = true;
  navigate();
  window.addEventListener("hashchange", navigate);
} catch {
  byId("loading").textContent = "The recorded sweep is unavailable. Refresh to try again.";
}
