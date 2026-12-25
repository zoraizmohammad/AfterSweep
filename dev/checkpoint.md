# Independent progress review

**Application PASS · Delivery PARTIAL · 25 December 2026.** **PASS** means the check met its stated expectation. **FAIL** means an observed mismatch. **PARTIAL** marks incomplete coverage, **BLOCKED** a missing prerequisite, and **NOT RUN** an unexecuted check.

## Assignment matrix

| Required behavior | Verdict | Evidence |
| --- | --- | --- |
| Python and PostgreSQL, job and status fields | PASS | Django models and migrations include both IDs, required timestamps, foreign key and four constrained states. |
| GET jobs with current status | PASS | Verified timestamp and then status ID descending, including ties. |
| POST creates a pending job | PASS | Verified one initial event, rollback, optional receipt and duplicate names. |
| PATCH appends an event | PASS | Verified earlier events survive, including repeat states. |
| DELETE removes history | PASS | Verified absence of both job and events. Retain the key after deletion. |
| Dashboard list, create, update and delete | PASS | Verified real IDs, blank rejection and refresh after each write. |
| Dashboard API errors | PASS | Verified visible failure, stale data and recovery. |
| MCP reads and guarded real write | PASS | Discovered exactly `list_jobs`, `get_morning_handoff` and `create_pending_job`. Matched PostgreSQL and browser state. |
| Portable useful skill | PASS | Copied only [shift-brief](../.agents/skills/shift-brief/SKILL.md). Checked live reads and inert names. |
| Automated MCP client coverage | PASS | SDK over Streamable HTTP with no LLM or API key. |
| Four services, Dockerfiles, Compose, Make targets and seed | PASS | Verified build, up, test, stop, clean and the sample loader. |
| Clean test entry point | PASS | Two clean copies, isolated resources, controlled assertion failure and cleanup. |
| Large-dataset design | PASS | README explains aggregate vs page, client limits and exact report cost. Rechecked 72 SQL timing ranges and query counts against the [scale runs](performance.md). |
| Local source, setup, agent configuration and MCP design | PASS | Checked README commands, ports, safety explanation and tracked dependencies. |
| Time spent | PARTIAL | [Work log](../handoff.md) includes observed durations from step 21. Earlier time is unknown. |
| AI usage and original session evidence | PARTIAL | Local evidence and corrections exist. Reviewer-facing coding transcripts or recordings still need links and privacy review. |
| External repository and transcript access | NOT RUN | No external publication or access test during local review. |

## Optional goals

| Goal | Verdict | Evidence |
| --- | --- | --- |
| Real-agent examples with expectations | PASS | [Evaluation record](agent-evals.md) covers eight cases. Ten completed turns including two corrective repeats matched paired database snapshots. The agent made eight report calls and one declined creation proposal. |
| Job history and status filtering | PASS | Verified individual timelines, status filters and newest-first order. |
| Sorting options | PARTIAL | Creation order is fixed. There is no interactive name or date sort. |
| Additional tests | PASS | Playwright lifecycle, fault recovery and unit tests passed. |

Native model approval and an approved model write with replay remain **BLOCKED** in the separate live-agent evaluation. A direct SDK write exercises persistence independently.

## Fresh independent checks

- Two clean source copies each passed `make test` with 50 Django tests, four MCP tests, 11 SDK session initializations, proxy smoke and migration drift checks. An intentional client assertion in a third copy returned Make exit 2. Teardown removed the failed project. Separate seeded database snapshots were byte-identical across isolation checks and survived the Make lifecycle.
- `make test-ui` passed with real services. The [browser matrix](ui/review.md) describes the flows and Chromium limits. The reviewer rehearsal used the dashboard on loopback port 8080, the MCP SDK on port 8001 and a separate workspace containing just the skill.
- **Three identical labels.** Independent recomputation from six PostgreSQL snapshots matched report counts, example IDs, order, labels and timestamps. The seeded report showed five events on four jobs, two recent unresolved jobs (#4 and #2) and three failures overall. Moving #2 to RUNNING retained both of its earlier failures, leaving one unresolved and two failed overall.
- The SDK created a third `wing-mesh-17` (#9). Marking it FAILED in the UI produced six events on five jobs, two unresolved (#9 and #4) and three failed overall. Deleting #9 removed both events. Replaying the key left the database unchanged with one unlinked receipt. #1 remained COMPLETED and #2 remained RUNNING.

This checkpoint evaluates local source. Verification of the final exported archive is recorded separately after extraction.
