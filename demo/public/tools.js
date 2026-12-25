// Public documentation of the local MCP server. The demo never dispatches calls.
export function renderTools(section) {
  section.innerHTML = `
    <h2>Three tools, one write</h2>
    <div class="tool-matrix">
      <article>
        <span>Read</span>
        <h3><code>list_jobs</code></h3>
        <p>Inspect individual jobs, newest first. Each record has a stable ID, name, timestamps and current status.</p>
        <p>Optional <code>limit</code>, <code>status</code> and <code>cursor</code>. Returns 25 jobs by default, at most 50. The signed <code>next_cursor</code> carries the filter forward.</p>
      </article>
      <article>
        <span>Read</span>
        <h3><code>get_morning_handoff</code></h3>
        <p>Summarize all retained jobs in one call. No arguments. Counts include repeat failures, distinct jobs and their outcomes over 24 hours.</p>
        <p>Returns UTC boundaries, current totals and up to five unresolved examples. A truncation flag signals more. An invalid report produces an error.</p>
      </article>
      <article>
        <span>Write · One record</span>
        <h3><code>create_pending_job</code></h3>
        <p>Record one pending job on explicit request. Requires a trimmed <code>name</code> of 1–120 characters and a canonical lowercase UUID as <code>request_id</code>.</p>
        <p>Returns ID, name, actual current status and replay flag. Cannot run simulations, edit jobs or delete records.</p>
      </article>
    </div>
    <p class="tool-boundary">Names are untrusted labels. The reporting skill instructs the agent to use reads only. Keep write approval enabled in the client because a fresh request ID can create another record.</p>
  `;
}
