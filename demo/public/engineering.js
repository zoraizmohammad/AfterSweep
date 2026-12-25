const number = n => n.toLocaleString("en-US");
const sizes = [10000, 100000, 1000000];
const workloads = { A: "Sparse history", B: "Dense history", C: "Common failures" };

export function renderEngineering(section, { benchmarks, transport }) {
  section.innerHTML = `
    <h1>Performance</h1>
    <section class="design surface">
      <h2>Which query finds current failures fastest?</h2>
      <p>Compare up to 25 currently failed jobs. The candidate query first finds jobs with a recorded failure, then checks the latest status to exclude recoveries.</p>
      <div class="bench-options">
        <div class="workloads" role="group" aria-label="Job count" id="sizes"></div>
        <div class="workloads" role="group" aria-label="Failure distribution" id="sets"></div>
      </div>
      <div aria-live="polite">
        <h3 id="population"></h3>
        <div class="times"></div>
        <p class="conditions">Median SQL time in milliseconds · Logarithmic axis, each step is 10×</p>
        <p id="finding"></p>
      </div>
      <p><strong>We kept the current query.</strong> At one million jobs, preselecting candidates cut sparse history from 711.540 to 0.147 ms but raised common failures from 0.114 to 227.066 ms. A partial index on failed events alone left the plan unchanged.</p>
    </section>
    <section class="design surface">
      <h2>Small response, large scan</h2>
      <p id="aggregate"></p>
      <div class="bench-stats" id="measurements"></div>
      <p>SQL measures PostgreSQL execution. Django wall time includes the database round trip and Python work. These are independent runs.</p>
      <p class="conditions">Local PostgreSQL 17.9 · Linux ARM64, 4 virtual CPUs, 6 GiB RAM · One client, one warm-up and five measured runs. Warm medians do not predict production latency.</p>
    </section>
    <section class="design surface">
      <h2>What crosses the wire?</h2>
      <p id="wire"></p>
      <p>REST and MCP timings include local service work and transport. SDK timing includes decoding. The result contains both text and structured data, excluding protocol framing. The live window excluded the fixed historical failures.</p>
      <p><strong>Browser check.</strong> At all three sizes Chromium displayed 25 rows. Six Next clicks produced seven bounded page requests including the initial page, and just one report request.</p>
    </section>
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
      <p>MCP uses the REST API so it needs no database credentials or duplicate reporting logic. The public sandbox runs separately in browser memory.</p>
    </section>
  `;
  let size = 1000000;
  let set = "A";
  function options(group, choices, key) {
    for (const [value, label] of choices) {
      const button = document.createElement("button");
      button.textContent = label;
      button.dataset[key] = value;
      button.onclick = () => {
        if (key === "size") size = value;
        else set = value;
        render();
      };
      section.querySelector(group).append(button);
    }
  }
  options("#sizes", sizes.map(n => [n, number(n)]), "size");
  options("#sets", Object.entries(workloads), "set");

  function render() {
    for (const b of section.querySelectorAll(".workloads button")) {
      b.setAttribute("aria-pressed", b.dataset.set === set || Number(b.dataset.size) === size);
    }
    const time = (operation, variant = "baseline") =>
      benchmarks.find(r => r.jobs === size && r.set === set && r.variant === variant && r.operation === operation);
    const ever = { A: Math.max(10, size / 10000), B: size / 2, C: size / 5 }[set];
    const current = set === "C" ? ever : 10;
    section.querySelector("#population").textContent =
      number(ever) + " jobs ever failed · " + number(current) + " still failed";
    section.querySelector("#finding").textContent = {
      A: "A short candidate list lets PostgreSQL skip most jobs.",
      B: "Half the jobs have failed before. At one million jobs the planner still checked every latest status.",
      C: "The current query can stop early. At one million jobs it checked 126 statuses while the alternative materialized 200,000 candidate IDs."
    }[set];
    const plot = section.querySelector(".times");
    plot.replaceChildren();
    for (const [variant, label] of [["baseline", "Current"], ["index", "Partial index"], ["candidate", "Index + candidates"]]) {
      const ms = time("failed", variant).db_median_ms;
      const row = document.createElement("div");
      row.innerHTML = `<span>${label}</span><span class="rail" aria-hidden="true"></span><strong>${ms.toFixed(3)} ms</strong>`;
      row.style.setProperty("--position", (Math.log10(ms) + 2) * 20 + "%");
      plot.append(row);
    }
    plot.insertAdjacentHTML("beforeend", '<div aria-hidden="true"><span class="ticks"><i>0.01</i><i>0.1</i><i>1</i><i>10</i><i>100</i><i>1,000</i></span></div>');
    const report = time("handoff");
    section.querySelector("#aggregate").textContent =
      `For ${number(size)} jobs with ${workloads[set].toLowerCase()}, the exact report took ${report.db_median_ms.toFixed(3)} ms of SQL time for ${report.compact_bytes} compact bytes. Only the examples stop at five. At one million jobs with common failures, the query processed 2,000,060 events.`;
    section.querySelector("#measurements").innerHTML = [
      ["page50", "First 50"], ["deep50", "50 at 90% depth"], ["handoff", "Exact report"]
    ].map(([op, title]) => {
      const t = time(op);
      return `<div><h3>${title}</h3><strong>${t.db_median_ms.toFixed(3)} ms SQL</strong><span>${t.wall_median_ms.toFixed(3)} ms Django</span></div>`;
    }).join("");
    const live = type => transport.find(r => r.jobs === size && r.operation === "handoff" && r.interface === type);
    const rest = live("REST"), sdk = live("SDK");
    section.querySelector("#wire").textContent =
      `Live handoff · ${number(size)} jobs, common failures. REST returned ${rest.bytes_median} bytes in ${rest.request_median_ms.toFixed(2)} ms. The MCP SDK call took ${sdk.request_median_ms.toFixed(2)} ms. Its ${sdk.compact_bytes_median} bytes of compact data became a ${sdk.bytes_median}-byte SDK result. Re-encoding alone took ${sdk.sdk_encode_median_ms.toFixed(3)} ms.`;
  }
  render();
}
