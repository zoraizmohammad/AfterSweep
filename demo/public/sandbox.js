// The dashboard edits a private copy. MCP Explorer keeps the original recordings.
export function sandbox({ jobs, histories, report }) {
  const sample = structuredClone({ jobs, histories, report });
  let jobId = Math.max(0, ...jobs.map(job => job.id));
  let eventId = Math.max(0, ...Object.values(histories).flat().map(event => event.id));
  let clock = Date.parse(report.end);

  // Advance the sample clock only on edits. Include the edit strictly before the cutoff.
  function refresh() {
    clock += 1000;
    const start = clock - 86400000;
    const current = { PENDING: 0, RUNNING: 0, COMPLETED: 0, FAILED: 0 };
    const affected = { ...current };
    const open = [];
    let events = 0;
    let count = 0;
    for (const job of sample.jobs) {
      current[job.current_status]++;
      const history = sample.histories[job.id];
      const failures = history.filter(event => event.status_type === "FAILED" &&
        Date.parse(event.timestamp) >= start && Date.parse(event.timestamp) < clock);
      if (!failures.length) continue;
      events += failures.length;
      count++;
      affected[job.current_status]++;
      if (job.current_status === "FAILED") {
        open.push({ id: job.id, name: job.name, status_timestamp: history[0].timestamp });
      }
    }
    open.sort((a, b) => Date.parse(b.status_timestamp) - Date.parse(a.status_timestamp) || b.id - a.id);
    sample.report = {
      start: new Date(start).toISOString(), end: new Date(clock).toISOString(), current,
      failure_events: events, affected_jobs: count, affected_now: affected,
      open_examples: open.slice(0, 5), truncated: open.length > 5,
    };
  }

  function record(job, status) {
    const timestamp = new Date(clock).toISOString();
    job.current_status = status;
    job.updated_at = timestamp;
    sample.histories[job.id].unshift({ id: ++eventId, status_type: status, timestamp });
    refresh();
  }

  function add(name) {
    const job = { id: ++jobId, name, created_at: new Date(clock).toISOString() };
    sample.jobs.unshift(job);
    sample.histories[job.id] = [];
    record(job, "PENDING");
    return job;
  }

  function remove(job) {
    sample.jobs = sample.jobs.filter(item => item.id !== job.id);
    delete sample.histories[job.id];
    refresh();
  }

  return { sample, add, record, remove };
}
