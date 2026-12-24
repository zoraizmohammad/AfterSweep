# AfterSweep handoff

## Current checkpoint

Phase 1 · Step 2 implemented. Eight watcher tests pass. No open questions or blockers.
Next, the orchestrator awaits the user's step 3 request. No watcher is running.
Resume with `git status -sb` and `git log -1 --oneline`. Phase review follows step 3.

## Progress

| Phase | Prompts | State |
| --- | --- | --- |
| 1. Engineering foundation | 1–3 | In progress · workflow only |
| 2. Jobs and first MCP read | 4–10 | Pending |
| 3. Agent tools and skill | 11–20 | Pending |
| 4. Dashboard | 21–27 | Pending |
| 5. Evaluation and delivery | 28–34 | Pending |

## Delivery requirements to carry forward

| Area | Expected behavior or evidence |
| --- | --- |
| Django and PostgreSQL | `Job` stores `id`, `name`, `created_at` and `updated_at`. `JobStatus` stores `id`, a `job` foreign key, `status_type` and `timestamp`. Support PENDING, RUNNING, COMPLETED and FAILED. |
| REST | On `/api/jobs/`, GET lists jobs with their latest status and POST creates a job with a PENDING entry. On `/api/jobs/<id>/`, PATCH appends a status and DELETE removes the job and its history. |
| Dashboard | Show names and current statuses. Support creation, status changes and deletion. Reject blank names, refresh after changes and display API errors. |
| MCP and skill | Provide a bounded read tool and a guarded real write tool. Treat job data as untrusted. Ship an installable folder with a `SKILL.md` teaching the overnight review through these tools. Automate at least one MCP client test without an LLM or API key. |
| Setup | Supply Dockerfiles and `docker-compose.yml` for PostgreSQL, backend, frontend and MCP. Provide Make targets for build, up, test, stop and clean plus sample data loading. Reviewers run `make test` first with only Make, Docker, Compose v2 and Bash, then try the skill on sample data with their own agent. |
| README | Include verified commands and app URL, exact configuration for one agent, skill installation, tool behavior and reasons for write safeguards. Explain how the UI, API and MCP handle millions of jobs and what “all jobs” returns. Record unfinished work, actual time spent and links to genuine AI transcripts or recordings. Verify reviewers can open the repository and evidence without requesting access. |

## Engineering history

### 2026-12-24T00:00:36-05:00 · P1 step 1 · Workflow baseline

This is the commit time from `git log -1 --format='%h %cI %s' --stat 4468731`.
The original notes below are preserved. Individual event times and a complete command log were not recorded.
The orchestrator committed `AGENTS.md`, `handoff.md`, `README.md`, `.gitignore` and five `.codex/agents/*.toml` files in `4468731`.

#### Prompt 1 · Engineering workflow

- The dedicated repository had an empty working tree and no commits. Kept `main` and the existing `origin`. Read all three pages of the Rescale brief outside Git.
- The judge defined checks before edits. Infrastructure wrote `.gitignore` and frontend/product wrote `README.md` in parallel. The orchestrator wrote the five role files, [AGENTS.md](AGENTS.md) and this handoff. The backend and MCP engineers reviewed their respective requirements in parallel.
- This session lacked a custom role selector, so the orchestrator used ordinary delegated tasks. Local `codex debug prompt-input` listed all five roles.
- **Independent judge verdict — PASS for prompt 1.** The instructions match the brief and ownership rules. All five TOML roles parsed, five local links resolved, 29 ignore checks passed and `git diff --cached --check` found no whitespace errors.
- No application or build targets exist yet. Await prompt 2. The first phase review is due after prompt 3. Track actual time and keep genuine session evidence for delivery.

### 2026-12-24T05:01:07Z · P1 step 2 · Baseline and acceptance criteria

The orchestrator ran `cat AGENTS.md handoff.md`, `git status -sb`, `git log -1 --format='%h %aI %s'` and `date -u +%FT%TZ`. Clean tree at `4468731`, existing upstream still absent. No files changed or blockers. The independent judge defined checks before editing for resumability, opt-in delivery, input validation, suppression and safe failure. Ordinary delegated tasks continued because this session lacks role selection. Next, infrastructure builds the watcher, frontend documents it and the judge writes isolated tests in parallel.

### 2026-12-24T05:02:04Z · P1 step 2 · Decision protocol

The orchestrator updated `AGENTS.md` and planned the `handoff.md` reorganization using the original notes and Git history. A single owner records the decision and keeps independent work moving. Stable IDs let the watcher identify pending decisions without transmitting discussion. `git diff --check` passed for the protocol and `git log -1 --format='%h %cI %s' --stat` confirmed the baseline. No blockers. Next, the orchestrator checks the integrated history against the watcher.

### 2026-12-24T05:02:11Z · P1 step 2 · Opt-in guide

The frontend and product engineer updated `README.md` against the agreed CLI. Separate terminal prompts keep credentials out of commands. `git diff --check -- README.md` and Python assertions on links and command text passed. No blocker for the guide. The orchestrator will verify the documented test command once the judge supplies the suite.

### 2026-12-24T05:02:20Z · P1 step 2 · Integration pending

The orchestrator used Python to reorganize `handoff.md` and preserve prior notes. `git diff --check` passed. The inventory check `ls dev` returned “No such file or directory” while workers were drafting the new files. Only integration depended on those files. Next, the orchestrator will recheck the inventory before running tests.

### 2026-12-24T05:02:48Z · P1 step 2 · Watcher

The infrastructure engineer built `dev/watch.py` with Python 3.9 standard library modules. Strict line matching limits message content. Separate local dry and live state reserves an ID before delivery to prevent retries after interruption. `python3 -B dev/watch.py --help` and temporary mocked smoke checks passed for filtering, rate limits, fallback and state corruption. No live calls or blockers. Next, the independent judge checks the delivery boundaries.

### 2026-12-24T05:02:55Z · P1 step 2 · Inventory recheck

The orchestrator reran `ls dev` and inspected `cat dev/watch.py` and `cat dev/test_watch.py`. Both files now existed, clearing the integration dependency without any corrective edits. Next, the judge runs isolated tests.

### 2026-12-24T05:03:01Z · P1 step 2 · Initial acceptance run

The judge authored `dev/test_watch.py` against the CLI and ran `python3 -B -m unittest discover -s dev -p 'test_watch.py' -v`. Seven tests passed on Python 3.9.6 using temporary files and mocked transports. The frontend engineer also verified the README command. No live credentials or delivery required. Next, the orchestrator checks the CLI across processes.

### 2026-12-24T05:03:11Z · P1 step 2 · Dry-run integration

The orchestrator ran `python3 -B dev/watch.py --once` with temporary `--state`, then twice with a temporary `--handoff` fixture. The real history was silent, only the pending fixture ID, phase and category appeared, and restart suppressed the repeat. No tracked changes or blockers. Next, infrastructure will restrict desktop execution to macOS and the judge will verify unsupported hosts.

### 2026-12-24T05:03:18Z · P1 step 2 · Failed desktop assertion

The judge added a non-macOS case in `dev/test_watch.py`. Running the same verbose unittest command passed the platform guard but failed the existing command assertion. The mock expected a bare executable name while the implementation now used an absolute path. Acceptance was pending. Next, the judge verifies the command against the intended restriction.

### 2026-12-24T05:03:27Z · P1 step 2 · Desktop restriction verified

The infrastructure engineer reported the `dev/watch.py` change to use Darwin only and `/usr/bin/osascript` to avoid PATH lookup. Inline `python3 -B` mocks verified no Linux process and the exact Darwin command. Earlier transport probes also covered HTTP 429 and hidden input failure. No production blocker. Next, the judge corrects the stale assertion.

### 2026-12-24T05:03:28Z · P1 step 2 · Test correction

The judge changed `dev/test_watch.py` to require the absolute path and reran `python3 -B -m unittest discover -s dev -p 'test_watch.py' -v`. All eight passed and `git diff --check` was clean. No blockers. Next, the orchestrator verifies the documented command and staged scope.

### 2026-12-24T05:03:46Z · P1 step 2 · Independent verdict

**PASS for step 2.** The judge reviewed the protocol and integrated files without edits. An isolated `python3 -B` check compared `git show HEAD:handoff.md` with the new history and verified five links, no pending IDs, five-second polling, resolution while deferred and a silent dry run from another directory. Live transport remains untested by design. No blockers. Next, the orchestrator reviews the staged files.

### 2026-12-24T05:03:51Z · P1 step 2 · Integration

The orchestrator ran `python3 -m unittest discover -s dev -p 'test_watch.py'` (eight passed), `git diff --cached` and `git diff --cached --check`. Reviewed `AGENTS.md`, `README.md`, `handoff.md`, `dev/watch.py` and `dev/test_watch.py`. No product or build dependencies changed. Use one watcher per checkout. Failure falls back to terminal without retry. No open decisions or blockers. Next, the orchestrator commits locally and waits for step 3.
