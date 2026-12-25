# Phase 3 engineering review

**PASS for the MCP and skill scope, December 24, 2026.** The dashboard and
final delivery remain open. No step 19 experiments or live model results
were available. The following measurements come from this review.

## Acceptance evidence

Two separate source copies passed `make test` on Docker 29.5.2, Linux ARM64
and Compose 2.40.3. The first engine had no images. The second reused build
cache. Both started with new databases and no prior startup or seed. Each
passed 42 Django tests, the migration check and 11 Streamable HTTP SDK
sessions. Eight optional notification tests passed separately. Between runs
a disposable copy deliberately inverted the deleted-job assertion. Make
returned 2. Teardown preserved the independent volume and other projects.

- The SDK discovered exactly two read tools and one additive, idempotent
  write. It verified closed schemas, annotations, cursor interoperability,
  literal labels, text and structured results. PostgreSQL snapshots matched
  around reads on 26 jobs and twice on 34 jobs after seeding.
- One creation added one job, one PENDING event and one receipt. A retry
  after discarded success returned the original ID. Two independent sessions
  racing on another key produced one creation and one replay. Database tests
  separately verified lock contention. Conflicts and invalid operations left
  data intact, including 33 malformed calls and four unsupported tool names.
- Replaying a RUNNING job preserved its state. Deleting it removed both events.
  The late retry left the receipt unlinked. A real HTTP timeout induced by
  blocking a replay prompted reuse of the same name and key. Retrying succeeded.
- **New challenge.** Grouping by name or relying on timestamps alone could
  silently hide failures. Two same-name jobs had interleaved events at a single
  timestamp and opposite final states. All three failures counted. The higher
  status ID per job left one job completed and only the other in the examples.
- The skill was copied alone into a separate workspace. Codex 0.179.0 resolved
  it and the three tools. Scripted requests through the app server completed
  both reads, prompted for creation and were declined for that write. The
  seeded database retained eight jobs, 26 events and zero receipts. This tests
  the client policy. Skill selection, interpretation and resistance to
  misleading text by an actual model remain unmeasured.

## Design tradeoffs

Django owns mutations, including normalized names and atomic receipt claims.
PostgreSQL uniqueness arbitrates concurrent inserts. Replay locks the job
before reading its latest status. Retaining a key after deletion prevents
resurrection but consumes storage. Neither a UUID nor MCP metadata proves
permission. There is no execution engine.

The three-entry registry keeps discovery and dispatch together. The MCP
boundary repeats field limits to reject bad input and check HTTP responses
without importing Django. Keep those limits aligned through integration
tests. The test harness repeats a few fixture keys across SQL and Python.
If more write cases appear, pass a single test manifest between them.
The server buffers HTTP responses before validation. Field and row bounds
limit successful results, with no fixed byte ceiling on the HTTP body.
Images and packages use version pins. Rebuilds still depend on upstream
registries and tags, with no digest or package-hash lock.

## Optional reproduction

The [scale investigation](performance.md) supersedes the original SQL
microbenchmark. The PostgreSQL numbers below are historical. For the exact
earlier script see `git show e60ed5a:dev/measure.py`.

To repeat the separate Unicode payload check, run this Bash block from the
project root. It creates 51 jobs in an isolated project with no host ports.

```bash
(
  set -eu
  c=(docker compose -p "as-review-$$-$RANDOM-payload" -f docker-compose.yml)
  trap '"${c[@]}" down --volumes --remove-orphans --rmi local' EXIT
  "${c[@]}" up --build --wait --wait-timeout 90
  "${c[@]}" run --rm --no-deps -T mcp python - < dev/payload_check.py
)
```

### PostgreSQL 17.9

The original script checked IDs, filters, counts and examples against
the demo at its UTC anchor. Temporary indexed tables then held 10,000 jobs,
each with PENDING followed by COMPLETED or, for every thousandth job, FAILED.
The script analyzed those tables and checked the returned IDs against the
generated order. The report counted ten failures on ten jobs and returned
the newest five with truncation.

Each operation issued one SQL statement. The table shows a single warm
`EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)` replay of that statement and
parameters. Sizes are compact UTF-8 JSON of the Python result.

| Population and operation | Plan observation | Execution ms | Bytes |
| --- | --- | ---: | ---: |
| 8 jobs, 26 events, default page | 8 latest-status probes | 0.013 | 1,312 |
| Same, FAILED page | 8 filter and 3 output probes | 0.015 | 528 |
| Same, handoff | 26 rows through WindowAgg | 0.039 | 491 |
| 10,000 jobs, limit 1 | 2 status probes | 0.009 | 277 |
| Same, limit 50 | 51 probes | 0.033 | 7,282 |
| Same, after 9,000 | Tuple index seek, 51 probes | 0.045 | 7,181 |
| Same, FAILED page | 10,000 filter and 10 output probes | 4.438 | 1,434 |
| Same, handoff | 20,000 rows through WindowAgg | 8.526 | 674 |

The deep measurement excludes the preceding 180 pages used to obtain the
signed cursor. The synthetic plans used local buffers and recorded zero
block reads. Timings exclude planning, serialization, HTTP and client work.
Temporary tables, uniform histories and warm caches cannot predict production
latency, concurrent throughput, disk spill or performance at millions of jobs.

### MCP SDK 1.26.0

[payload_check.py](payload_check.py) uses a 120-character repeated rocket
label to exercise Unicode escaping. It creates one job through MCP and 50
through REST, then marks all FAILED through REST. It compares pages with
REST and verifies the latest five distinct IDs and truncation.

| Tool | Compact structured bytes | SDK result bytes |
| --- | ---: | ---: |
| create_pending_job | 542 | 2,394 |
| list_jobs, 25 plus cursor | 15,695 | 63,363 |
| list_jobs, 50 plus cursor | 31,236 | 126,320 |
| get_morning_handoff | 3,058 | 12,583 |

SDK bytes include both structured data and JSON text, excluding HTTP and
JSON-RPC framing. These observations vary with IDs, escaping, timestamps
and cursors. They are neither guaranteed maxima nor token counts.
