# Why I Built AfterSweep This Way

**Mohammad Zoraiz**

An engineer starts the morning with three failed jobs on the dashboard. Only two failed during the last day. Two more had failures but have since changed state. I built AfterSweep around one question. Which IDs should the engineer investigate first?

The dashboard lets a person inspect the evidence. An agent can get the same answer in one call, even when the job list spans thousands of pages. Both work with recorded states. Neither can run a simulation.

## 1. Start with the morning handoff

A current-state filter misses recoveries and includes older failures. Counting events alone overstates the number of jobs when one fails repeatedly. I wanted all three perspectives visible together.

In the [sample sweep](README.md#try-an-overnight-sweep), five failures affected four jobs. One completed, one is running and two remain failed. The handoff leads with those two IDs. Opening either history makes the result checkable, even when two jobs share a name.

## 2. Give both interfaces one source of truth

I chose one Django API backed by PostgreSQL. Nginx proxies browser requests. The MCP server validates tool inputs and responses, then calls fixed REST endpoints. Django owns transactions, name validation and status ordering.

Direct SQL from MCP would save an HTTP round trip but require database credentials in another service. Duplicating the reporting query would also let a bug fix reach one interface and miss the other. The extra hop buys a single place to define what counts as a failure.

## 3. Preserve every accepted status

Overwriting a status would erase the difference between a clean completion and recovery after failure. Each [update](backend/jobs/services.py) locks the job before timestamping a new event and updates the parent in the same transaction. Higher event IDs break timestamp ties.

The [report query](backend/jobs/handoff.py) counts failures before reducing history to each job’s latest event. One statement keeps totals and examples on one snapshot, even during concurrent writes. History grows with every change. Deleting the job removes its events, so this cannot serve as a permanent audit log.

## 4. Limit agent authority

I gave the agent two reads and one narrowly defined write. It can create a pending record on explicit request. Changing or deleting existing work stays in the human workflow. There is no execution endpoint.

A job name can look like a command. The [reporting skill](.agents/skills/shift-brief/SKILL.md) treats names as labels and uses only reads. The server restricts available operations, but a client must enforce approval. An annotation cannot establish human intent, and an agent with fresh keys can still create unwanted records.

## 5. Make a lost reply recoverable

If a creation commits and its reply disappears, an ordinary retry can create a duplicate. Names cannot identify intent because two legitimate jobs can have identical names.

The client supplies a UUID. PostgreSQL enforces its uniqueness. Django claims the key, inserts the job and initial event, and links the receipt atomically. Retrying with the same trimmed name returns the original ID and current state. A different name on a live receipt returns HTTP 409.

Deletion clears the link but reserves the key. A late retry gets 410. Keeping receipts indefinitely costs storage. Expiring them would require an explicit limit on how long retries remain safe.

## 6. Budget the result separately from the query

Deep offsets make the database walk past earlier rows. Signed keyset cursors resume at an indexed boundary and retain the filter. Pages contain at most 50 records.

For “all jobs,” the agent needs global counts. PostgreSQL computes them and returns at most five unresolved examples, newest first, with a truncation flag. That saves context space. Exact totals still require processing history. At higher report frequency I would measure the cost of incremental summaries, including deletions and late events.

## 7. Reject a fast query when the workload changes

I tested a [partial index and candidate query](dev/query_variants.py) that finds IDs with any historical failure, then checks their latest status. On a million synthetic jobs, only 100 candidates survived the first step in the sparse case. Checking them eliminated 90 recoveries. Median SQL time fell from **711.540 to 0.147 ms**.

When 20% were currently failed, the existing ordered scan needed only 126 checks for 25 matches plus lookahead. The alternative materialized 200,000 IDs. Time rose from **0.114 to 227.066 ms**.

These [local PostgreSQL 17.9 measurements](dev/performance.md) used one client, a warm-up and five timed replays per query. They exclude HTTP and rendering. I retained the simpler query. A real distribution of failure density, filter frequency and concurrent write load would guide another experiment.

## 8. Keep the dashboard lightweight

Semantic HTML, native JavaScript modules and CSS served by non-root Nginx need no frontend build pipeline. Native dialogs help with keyboard use. The tradeoff is explicit work to manage focus, stale responses and pagination. More screens sharing editable state could justify a component framework.

## 9. Use AI to challenge the implementation

I directed Codex to separate implementation from acceptance testing. The judge [dropped a successful PATCH reply](dev/ui/review.md#lost-status-response--25-december-2026). Failed still looked Failed. Repeating the action could add another event. The frontend specialist added **View history** to the warning. The rerun verified one PATCH and one new event, even when a later change removed the row from the filter.

In [agent evaluations](dev/agent-evals.md), one response omitted the distinction between global totals and a page. Another suggested a shared cause from timing alone. Explicit skill instructions corrected both on fresh data. SDK writes persisted. The client blocked the model’s proposed write before transport. Approved model replay remains untested.

## 10. Before sharing a deployment

I would first authenticate callers and scope jobs, queries and receipts to authorized projects. Then I would enforce write quotas, record approvals and monitor report latency and failed requests. Connecting an execution platform would require separate permission and cost controls. Creating a database row should never silently acquire that authority.
