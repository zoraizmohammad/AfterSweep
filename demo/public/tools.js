// Everything shown here comes from an isolated SDK capture. No dispatch path.
const tools = {
  get_morning_handoff: {
    purpose: "Which failures still need attention?",
    bounds: "No arguments. One report covers all retained jobs over a rolling 24 hours. Up to five unresolved examples accompany the totals. Check truncated for more.",
    safety: "Failure events count repeats. The reporting skill uses this single call for global totals.",
  },
  list_jobs: {
    purpose: "Which jobs are in a given state now?",
    bounds: "Optional limit, status and signed cursor. Each page contains up to 50 jobs, newest first, with 25 by default.",
    safety: "Keep the filter when following next_cursor. A page of current failures cannot tell you which jobs failed yesterday and recovered.",
  },
  create_pending_job: {
    purpose: "Record one pending job on explicit request",
    bounds: "Supply a name of 1–120 characters after trimming and a fresh lowercase UUID as request_id. Returns one ID, name, current status and replay flag.",
    safety: "Keep write approval enabled. A fresh ID can create another record. The read-only reporting skill never uses this tool.",
  },
};

function receipt(section, { arguments: args, created, replayed, lateError }) {
  const steps = [
    ["Send one creation request", "A fresh request ID identifies this intent. The same job name can belong to other jobs.", args],
    ["Commit once", `Django saved job #${created.id}, one Pending event and the receipt together in PostgreSQL.`, created],
    ["Imagine the response gets lost", "The recording captured success. Suppose the client never received that reply. It cannot tell whether the commit happened."],
    ["Retry the same request", "Reuse both the request ID and name. A different name would conflict with the original intent.", args],
    ["Recover the original record", `The receipt pointed back to job #${replayed.id}. The replay added no job or status event.`, replayed],
    ["Delete through REST", "A separate REST request deleted the job and its history. Only the reserved key remains. There is no MCP delete tool."],
    ["Reject a late retry", "The same request now returns a tool error. The deleted job stayed deleted.", lateError],
  ];
  const prev = section.querySelector("#receipt-prev");
  const next = section.querySelector("#receipt-next");
  const details = section.querySelector("#receipt-json");
  function show(i) {
    const [title, body, payload] = steps[i];
    section.querySelector("#receipt-step").textContent = `${i + 1} / ${steps.length}`;
    section.querySelector("#receipt-title").textContent = title;
    section.querySelector("#receipt-body").textContent = body;
    details.hidden = !payload;
    details.textContent = typeof payload === "string" ? payload : JSON.stringify(payload, null, 2);
    prev.disabled = i === 0;
    prev.onclick = () => show(i - 1);
    next.textContent = i === steps.length - 1 ? "Restart" : "Next step →";
    next.onclick = () => show((i + 1) % steps.length);
  }
  show(0);
}

export function renderTools(section, data) {
  const { explorer } = data;
  section.innerHTML = `
    <h1>MCP Explorer</h1>
    <p class="tool-intro">Inspect calls recorded with the Model Context Protocol SDK against the Docker application. These examples stay fixed when you edit the sandbox. No live agent or server is connected.</p>
    <div class="tool-picker surface" role="group" aria-label="Recorded tool">
      ${Object.keys(tools).map(name => `
        <button data-tool="${name}">
          <small>${name === "create_pending_job" ? "Write · One job" : "Read"}</small>
          <code>${name}</code>
        </button>
      `).join("")}
    </div>
    <section class="tool-example surface">
      <div class="tool-copy">
        <h2 id="tool-purpose"></h2>
        <p id="tool-bounds"></p>
        <p id="tool-safety"></p>
        <label>Recorded sweep
          <select id="recording-state">
            <option value="before">Before status change</option>
            <option value="after">After status change</option>
          </select>
        </label>
      </div>
      <div class="tool-payload">
        <details><summary>Input schema</summary><pre id="schema-json" tabindex="0"></pre></details>
        <details open><summary>Example arguments</summary><pre id="args-json" tabindex="0"></pre></details>
        <details open><summary>Recorded structured response</summary><pre id="result-json" tabindex="0"></pre></details>
      </div>
    </section>
    <p class="tool-intro">Job names are untrusted labels. The server exposes two reads and one record creation through Django. No tool can delete jobs, change status, run commands or launch a solver.</p>
    <section class="tool-receipt surface">
      <h2>What if the creation reply gets lost?</h2>
      <p>Step through a recorded SDK write and replay. The lost reply is illustrative.</p>
      <div class="receipt-nav">
        <button id="receipt-prev">← Back</button><span id="receipt-step"></span><button id="receipt-next"></button>
      </div>
      <div class="receipt-content" aria-live="polite">
        <div><h3 id="receipt-title"></h3><p id="receipt-body"></p></div>
        <pre id="receipt-json"></pre>
      </div>
    </section>
  `;
  const picker = section.querySelectorAll("[data-tool]");
  const state = section.querySelector("#recording-state");
  function show(name) {
    const write = name === "create_pending_job";
    for (const button of picker) button.setAttribute("aria-pressed", button.dataset.tool === name);
    for (const [field, text] of Object.entries(tools[name])) {
      section.querySelector("#tool-" + field).textContent = text;
    }
    state.parentElement.hidden = write;
    state.onchange = () => show(name);
    const example = {
      schema: explorer.schemas[name],
      args: write ? explorer.arguments : {},
      result: write ? explorer.created : data[state.value].mcp[name],
    };
    for (const [field, payload] of Object.entries(example)) {
      const pre = section.querySelector("#" + field + "-json");
      pre.textContent = JSON.stringify(payload, null, 2);
      pre.scrollTop = 0;
    }
  }
  for (const button of picker) button.onclick = () => show(button.dataset.tool);
  show("get_morning_handoff");
  receipt(section, explorer);
}
