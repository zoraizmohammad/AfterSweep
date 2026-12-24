const states = ["PENDING", "RUNNING", "COMPLETED", "FAILED"];
const exampleLimit = 5;

// Date alone would round away the microseconds that distinguish the two
// sides of a reporting boundary. Accept the UTC forms emitted by Django.
function utcMicros(value) {
  if (typeof value !== "string") return null;
  const match = /^(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(?:\.(\d{1,6}))?(?:Z|\+00:00)$/.exec(value);
  if (!match) return null;
  const [, seconds, fraction = ""] = match;
  const date = new Date(seconds + "Z");
  if (!Number.isFinite(date.getTime()) || date.toISOString().slice(0, 19) !== seconds) return null;
  return BigInt(date.getTime()) * 1000n + BigInt(fraction.padEnd(6, "0"));
}

function count(value) {
  return Number.isSafeInteger(value) && value >= 0;
}

function validCounts(group) {
  return group && Object.keys(group).length === states.length &&
    states.every(state => count(group[state]));
}

export function validReport(report) {
  if (!report || Object.keys(report).length !== 8) return false;
  const start = utcMicros(report.start);
  const end = utcMicros(report.end);
  if (start === null || end === null || end - start !== 86_400_000_000n) return false;

  const { current, affected_now: now, affected_jobs: jobs, failure_events: events } = report;
  if (!validCounts(current) || !validCounts(now) || !count(jobs) || !count(events) ||
      jobs > events || (jobs === 0 && events !== 0) ||
      states.some(state => now[state] > current[state]) ||
      states.reduce((sum, state) => sum + now[state], 0) !== jobs) return false;

  const examples = report.open_examples;
  if (!Array.isArray(examples) || examples.length !== Math.min(now.FAILED, exampleLimit) ||
      report.truncated !== (now.FAILED > exampleLimit)) return false;

  const ids = new Set();
  for (const item of examples) {
    if (!item || Object.keys(item).length !== 3 || !count(item.id) || !item.id || ids.has(item.id) ||
        typeof item.name !== "string" || !/^[^\0\ud800-\udfff]{1,120}$/u.test(item.name) ||
        !/[^\p{White_Space}\u001c-\u001f]/u.test(item.name)) return false;
    const at = utcMicros(item.status_timestamp);
    if (at === null || at < start || at >= end) return false;
    ids.add(item.id);
  }
  return true;
}
