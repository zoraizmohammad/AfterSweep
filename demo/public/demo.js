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
  let snapshot = "before";
  let filter = "";
  const history = byId("history");
  const mcp = byId("mcp");

  function showHistory(id) {
    const job = data[snapshot].jobs.find(item => item.id === id);
    byId("history-id").textContent = "#" + id;
    byId("history-name").textContent = job.name;
    byId("history-state").textContent = (snapshot === "before" ? "Before" : "After") +
      " · " + states[job.current_status] + " · Newest event first · UTC";
    const list = byId("history-events");
    list.replaceChildren();
    for (const event of data[snapshot].histories[id]) {
      const row = create("li");
      row.dataset.id = event.id;
      row.dataset.state = event.status_type;
      row.append(create("strong", states[event.status_type]), create("span", "Event #" + event.id), utc(event.timestamp));
      list.append(row);
    }
    const other = twins.find(item => item.id !== id && item.name === job.name);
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
    const jobs = data[snapshot].jobs.filter(job => !filter || job.current_status === filter);
    byId("job-count").textContent = jobs.length;
    for (const job of jobs) {
      const row = create("tr");
      row.dataset.id = job.id;
      const name = historyButton(job, job.name);
      name.className = "name";
      const status = create("span", states[job.current_status], "status");
      status.dataset.state = job.current_status;
      const updated = utc(job.updated_at);
      if (snapshot === "after" && job.id === data.changedId) {
        row.className = "changed";
        name.append(create("span", "Changed", "change-tag"));
      }
      const contents = [
        name, create("span", "#" + job.id, "job-id"), status,
        utc(job.created_at), updated, historyButton(job, "View →"),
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
    const { report } = data[snapshot];
    const { affected_jobs: affected, affected_now: now, current } = report;
    for (const button of document.querySelectorAll("[data-snapshot]")) {
      button.setAttribute("aria-pressed", button.dataset.snapshot === snapshot);
    }
    byId("window").replaceChildren(utc(report.start), " → ", utc(report.end));
    byId("lead").textContent = now.FAILED === 1
      ? "1 affected job still needs attention."
      : now.FAILED + " of " + affected + " affected jobs still need attention.";
    byId("brief-events").textContent = report.failure_events;
    byId("brief-affected").textContent = affected;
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
    const after = snapshot === "after";
    byId("change").replaceChildren(
      create("strong", "Job #" + changed.id + (after ? " is now Running. " : " failed twice. ")),
      after ? "Both failure events remain recorded. The other jobs are unchanged." :
        "Choose After to see what changes when it returns to Running."
    );
    renderRows();
  }

  for (const [key, name] of Object.entries({ "": "All", ...states })) {
    const label = create("label");
    const input = create("input");
    input.type = "radio";
    input.name = "status";
    input.value = key;
    input.checked = !key;
    input.onchange = () => { filter = key; renderRows(); };
    label.append(input, create("span", name));
    document.querySelector(".filters").append(label);
  }
  for (const button of document.querySelectorAll("[data-snapshot]")) {
    button.onclick = () => { snapshot = button.dataset.snapshot; render(); };
  }
  byId("reset").onclick = () => {
    snapshot = "before";
    filter = "";
    document.querySelector(".filters input").checked = true;
    render();
  };
  byId("twin-name").textContent = changed.name;
  byId("twins").append(historyButton(twins[0], "#" + twins[0].id), " and ", historyButton(twins[1], "#" + twins[1].id));
  function output(tool) {
    for (const button of mcp.querySelectorAll("[data-tool]")) {
      button.setAttribute("aria-pressed", button.dataset.tool === tool);
    }
    byId("mcp-output").textContent = JSON.stringify(data[snapshot].mcp[tool], null, 2);
    byId("mcp-output").scrollTop = 0;
  }
  for (const button of mcp.querySelectorAll("[data-tool]")) button.onclick = () => output(button.dataset.tool);
  byId("inspect").onclick = () => {
    byId("mcp-caption").textContent = (snapshot === "before" ? "Before" : "After") + " · Recorded structuredContent · Read-only";
    output("get_morning_handoff");
    mcp.showModal();
  };
  for (const dialog of [mcp, history]) dialog.querySelector(".close").onclick = () => dialog.close();
  render();
}

try {
  const response = await fetch("./data.json");
  if (!response.ok) throw new Error();
  const data = await response.json();
  dashboard(data);
  renderEngineering(byId("engineering"), data);
  renderEvaluation(byId("evaluation"), data);
  byId("loading").hidden = true;
  navigate();
  window.addEventListener("hashchange", navigate);
} catch {
  byId("loading").textContent = "The recorded sweep is unavailable. Refresh to try again.";
}
