# Scaling the morning review

**Keep the existing queries.** On this local PostgreSQL installation the
candidate filter helped enormously when almost no jobs had ever failed.
With common failures it turned a short ordered scan into a much larger join.
The partial index alone left the production filter plan unchanged.

## Reproduce

From the repository root with Bash, Docker and Compose v2, run each size
sequentially. Save the output outside the repository.

```bash
out=$(mktemp -d)
for jobs in 10000 100000 1000000; do
  UI=1 bash dev/benchmark.sh "$jobs" > "$out/$jobs.jsonl" || break
done
echo "$out"
```

Omit `UI=1` to skip Chromium. Each run builds an isolated Compose project
without published ports, checks the database name and emptiness, and removes
its volume on exit. No development seed or host language runtime is needed.
These optional experiments are separate from `make test`. Each JSON line
records settings, validation, measurements or the browser probe. The SQL
measurements include the final full plan.

Measured December 25, 2026 UTC on Linux ARM64 under Colima, 4 virtual CPUs,
6 GiB configured RAM, Docker 29.5.2 and Compose 2.40.3. PostgreSQL 17.9 used
128 MB shared buffers, 4 MB work memory and up to two workers per gather.
One client, fixed order A → B → C, warm-up then five observations per
operation. No concurrent load, cold-cache control or production latency target.

## Current FAILED filter

All times here are median PostgreSQL execution milliseconds for a 25-row
request. The [SQL results](benchmark-results.csv) include extrema, Django
wall time, query count, response size, buffer counters and final plan shape.

| Jobs | Population | Status rows | Ever failed | Failed now | Current SQL | Partial index | Index + candidates |
| ---: | :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| 10,000 | A | 20,060 | 10 | 10 | 4.114 | 4.194 | 0.020 |
| 10,000 | B | 25,050 | 5,000 | 10 | 4.499 | 4.219 | 4.110 |
| 10,000 | C | 20,060 | 2,000 | 2,000 | 0.069 | 0.069 | 1.867 |
| 100,000 | A | 200,060 | 10 | 10 | 51.000 | 51.659 | 0.027 |
| 100,000 | B | 250,050 | 50,000 | 10 | 76.284 | 66.645 | 65.313 |
| 100,000 | C | 200,060 | 20,000 | 20,000 | 0.108 | 0.110 | 35.150 |
| 1,000,000 | A | 2,000,150 | 100 | 10 | 711.540 | 721.390 | 0.147 |
| 1,000,000 | B | 2,500,050 | 500,000 | 10 | 704.852 | 720.670 | 716.433 |
| 1,000,000 | C | 2,000,060 | 200,000 | 200,000 | 0.114 | 0.123 | 227.066 |

[Fixtures and checks](measure.py) use January 1, 2026 UTC events, with a
January 2 midnight cutoff. Every job starts pending. A and B return the same
failed IDs 10 through 1, oldest in creation order. Other jobs finish completed.
C fails every fifth job. Job 1 has 60 additional running events. A separate
rolled-back eight-job fixture exercises duplicates, tied timestamps, repeats
and recoveries. Checks cover IDs, latest states, order, decoded cursor position
and scope, continuation, counts and examples. Every measured read used one SQL
statement. All three variants passed.

The [experimental index](query_variants.py) stores job IDs for historical
FAILED rows. Only the candidate variant explicitly uses historical membership,
and it still verifies the latest status by timestamp and ID. At one million jobs:

- A used the partial index to find 100 candidates and eliminated 90 recoveries.
- B still ran one million latest-status checks. The planner chose job order first.
- C needed just 126 status checks plus 26 output probes in the original plan.
  The alternative materialized 200,000 IDs and rejected 5,199,649 join pairs.
  Its last plan read 11,000 temporary blocks and wrote 440.

An extra index also costs storage and maintenance on writes. If sparse current
failures dominate real traffic, evaluate an indexed current status maintained
atomically with the history. Test write contention and reconciliation first.

## Pages and exact reports

Median SQL milliseconds for C. The deep page starts at 90% of the population
using a signed cursor built from the known boundary. History reads 25 of 62
events. The alternatives target only the FAILED filter.

| Jobs | First 25 | First 50 | Deep 50 | History | Handoff |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 10,000 | 0.017 | 0.029 | 0.027 | 0.039 | 7.337 |
| 100,000 | 0.023 | 0.039 | 0.041 | 0.025 | 96.275 |
| 1,000,000 | 0.028 | 0.046 | 0.049 | 0.033 | 1,208.062 |

After 900,000 jobs the ordered index still returned just 51 rows including
lookahead. The million-job C handoff returned 712 compact bytes, but WindowAgg
processed 2,000,060 events before reducing to one row per job. Exact totals
need the entire cohort. Only the example branch can stop at five. The last
plan recorded 1,984,500 shared hits, 30,303 shared reads and 6,885 temporary
blocks each way. Shared reads can hit the OS cache. If report demand grows,
profile longer histories and consider incremental summaries with explicit
cutoff, deletion and late-event semantics.

## Transport and browser

[Transport results](transport-results.csv) include minimum, median and maximum
times. At one million jobs in C, the live endpoint's rolling window excluded
the fixed historical events. It reported 200,000 current failures and zero
recent examples. The fixed-cutoff SQL benchmark above includes recent failures.

| Operation | REST body bytes | SDK compact bytes | SDK result bytes | REST ms | SDK ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| Page 25 | 4,227 | 3,975 | 9,923 | 4.60 | 25.66 |
| Page 50 | 8,312 | 7,810 | 19,468 | 4.49 | 26.25 |
| History | 2,417 | — | — | 4.72 | — |
| Live handoff | 325 | 296 | 810 | 981.25 | 996.72 |

SQL time comes from separate `EXPLAIN (ANALYZE, BUFFERS, TIMING OFF)` replays.
Django wall time covers the query helper including database round trip and
Python materialization. REST and MCP request times include local transport
and server work. SDK time also includes client decoding. These independent
samples cannot be subtracted to estimate pure network time. Re-encoding the
50-job SDK result alone took 0.030 ms median. MCP 1.26.0 CallToolResult includes
both text and structured data, excluding HTTP and JSON-RPC framing. All sizes
are UTF-8 bytes. Longer labels change them substantially.

[Chromium 140](ui/scale.py) displayed 25 rows throughout six Next clicks.
At every size it made seven bounded job requests with six distinct cursors
and one handoff request. No repeated report or full-list download appeared.

| Jobs | Post-GC JS heap, initial → final (bytes) | Next min / median / max ms |
| ---: | ---: | ---: |
| 10,000 | 1,352,948 → 2,068,692 | 117 / 130 / 148 |
| 100,000 | 1,438,048 → 2,133,492 | 113 / 117 / 144 |
| 1,000,000 | 1,464,660 → 2,131,320 | 113 / 127 / 130 |

Both heap readings followed forced collection. They measure used JavaScript
heap at initial render and after navigation, excluding browser process memory.
Next timings include Playwright click and row detection, excluding the first
warm-up click. Six clicks cannot establish long-term memory stability.
