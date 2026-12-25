import { renderTools } from "./tools.js";

const scenarios = [
  ["A", "Sparse history", "100 jobs ever failed. Only ten remain failed.",
    "The index narrows the search to 100 candidates. The latest event rules out 90 recoveries."],
  ["B", "Dense history", "500,000 jobs ever failed. The same ten remain failed.",
    "PostgreSQL chose job order first and still checked one million latest statuses."],
  ["C", "Common failures", "200,000 jobs are currently failed, one in every five.",
    "The current query finds 26 matches in 126 checks. The alternative materializes 200,000 candidate IDs."],
];

export function renderEngineering(section, { benchmarks }) {
  section.innerHTML = `
    <h1>Engineering decisions</h1>
    <section class="surface design">
      <h2>Two ways in, one definition of failure</h2>
      <p>The browser and the agent both ask Django for the same report. Django owns validation, transactions and the rule for the latest status. If timestamps tie, the larger event ID wins.</p>
      <figure>
        <figcaption>Local application · Request paths</figcaption>
        <div class="flow">
          <div class="flow-inputs">
            <div>Browser dashboard <small>Jobs and history</small></div>
            <div>Agent with installed skill <span aria-hidden="true">→</span> MCP service <small>Three tools over HTTP</small></div>
          </div>
          <div class="flow-api">Django REST API <small>Shared queries and writes</small></div>
          <div>PostgreSQL <small>Jobs, events and receipts</small></div>
        </div>
      </figure>
      <p>MCP uses the REST API so it needs no database credentials or duplicate reporting logic. This public page reads only recorded responses.</p>
    </section>
    <section id="tool-guide"></section>
    <section class="design surface">
      <h2>What if the creation reply never arrives?</h2>
      <p>Example based on the tested write path. The request ID identifies the intent. Two jobs can legitimately have the same name.</p>
      <ol class="retry-flow">
        <li>Send one name with a fresh request ID.</li>
        <li>Django commits the job, Pending event and receipt together.</li>
        <li>The reply is lost after commit.</li>
        <li>Retry with the same ID and name.</li>
        <li>Receive the original job and its current status without a duplicate.</li>
        <li>After deletion the key stays reserved. A late retry cannot recreate the job.</li>
      </ol>
    </section>
    <section class="design surface">
      <h2>Filtering one million jobs</h2>
      <p>We tried using an index of past failures to find candidates, then checked each candidate’s latest state. Select a workload to compare a page of up to 25 current failures.</p>
      <div class="workloads" role="group" aria-label="Failure distribution"></div>
      <div aria-live="polite">
        <h3 id="population"></h3>
        <div class="times"></div>
        <p id="finding"></p>
      </div>
      <p class="conditions">Median SQL execution time in milliseconds · Logarithmic scale, each step is 10× · Local PostgreSQL 17.9 · One warm-up and five measured replays per query, one client.</p>
      <p><strong>We kept the existing query.</strong> Sparse history gave a large win, but common failures made the candidate query much slower. The partial index alone left the original plan unchanged.</p>
    </section>
    <section class="design surface">
      <h2>Five examples still require an exact count</h2>
      <p id="aggregate"></p>
    </section>`;
  renderTools(section.querySelector("#tool-guide"));
  const time = (set, variant, operation = "failed") =>
    benchmarks.find(r => r.set === set && r.variant === variant && r.operation === operation);
  const group = section.querySelector(".workloads");
  const plot = section.querySelector(".times");
  function show([set, , population, finding]) {
    for (const b of group.children) b.setAttribute("aria-pressed", b.dataset.set === set);
    section.querySelector("#population").textContent = population;
    section.querySelector("#finding").textContent = finding;
    plot.replaceChildren();
    for (const [variant, label] of [["baseline", "Current"], ["index", "Index only"], ["candidate", "Index + candidates"]]) {
      const ms = time(set, variant).db_median_ms;
      const row = document.createElement("div");
      row.innerHTML = `<span>${label}</span><span class="rail" aria-hidden="true"></span><strong>${ms.toFixed(3)} ms</strong>`;
      row.style.setProperty("--position", (Math.log10(ms) + 1) * 25 + "%");
      plot.append(row);
    }
    plot.insertAdjacentHTML("beforeend", '<div aria-hidden="true"><span class="ticks"><i>0.1</i><i>1</i><i>10</i><i>100</i><i>1,000</i></span></div>');
  }
  for (const scenario of scenarios) {
    const b = document.createElement("button");
    b.textContent = scenario[1];
    b.dataset.set = scenario[0];
    b.onclick = () => show(scenario);
    group.append(b);
  }
  show(scenarios[0]);
  const report = time("C", "baseline", "handoff");
  section.querySelector("#aggregate").textContent =
    `In the common-failure workload, PostgreSQL processed 2,000,060 events in ${(report.db_median_ms / 1000).toFixed(2)} seconds median SQL time. The compact report was ${report.compact_bytes} bytes. The agent gets installation-wide totals and up to five unresolved examples in one call. The example limit applies after counting. These warm local measurements cannot predict production latency.`;
}
