# AfterSweep handoff

## Progress

| Phase | Prompts | State |
| --- | --- | --- |
| 1. Engineering foundation | 1–3 | In progress · workflow only |
| 2. Jobs and first MCP read | 4–10 | Pending |
| 3. Agent tools and skill | 11–20 | Pending |
| 4. Dashboard | 21–27 | Pending |
| 5. Evaluation and delivery | 28–34 | Pending |

## Prompt 1 · Engineering workflow

- The dedicated repository had an empty working tree and no commits. Kept `main` and the existing `origin`. Read all three pages of the Rescale brief outside Git.
- The judge defined checks before edits. Infrastructure wrote `.gitignore` and frontend/product wrote `README.md` in parallel. The orchestrator wrote the five role files, [AGENTS.md](AGENTS.md) and this handoff. The backend and MCP engineers reviewed their respective requirements in parallel.
- This session lacked a custom role selector, so the orchestrator used ordinary delegated tasks. Local `codex debug prompt-input` listed all five roles.
- **Independent judge verdict — PASS for prompt 1.** The instructions match the brief and ownership rules. All five TOML roles parsed, five local links resolved, 29 ignore checks passed and `git diff --cached --check` found no whitespace errors.
- No application or build targets exist yet. Await prompt 2. The first phase review is due after prompt 3. Track actual time and keep genuine session evidence for delivery.

## Delivery requirements to carry forward

| Area | Expected behavior or evidence |
| --- | --- |
| Django and PostgreSQL | `Job` stores `id`, `name`, `created_at` and `updated_at`. `JobStatus` stores `id`, a `job` foreign key, `status_type` and `timestamp`. Support PENDING, RUNNING, COMPLETED and FAILED. |
| REST | On `/api/jobs/`, GET lists jobs with their latest status and POST creates a job with a PENDING entry. On `/api/jobs/<id>/`, PATCH appends a status and DELETE removes the job and its history. |
| Dashboard | Show names and current statuses. Support creation, status changes and deletion. Reject blank names, refresh after changes and display API errors. |
| MCP and skill | Provide a bounded read tool and a guarded real write tool. Treat job data as untrusted. Ship an installable folder with a `SKILL.md` teaching the overnight review through these tools. Automate at least one MCP client test without an LLM or API key. |
| Setup | Supply Dockerfiles and `docker-compose.yml` for PostgreSQL, backend, frontend and MCP. Provide Make targets for build, up, test, stop and clean plus sample data loading. Reviewers run `make test` first with only Make, Docker, Compose v2 and Bash, then try the skill on sample data with their own agent. |
| README | Include verified commands and app URL, exact configuration for one agent, skill installation, tool behavior and reasons for write safeguards. Explain how the UI, API and MCP handle millions of jobs and what “all jobs” returns. Record unfinished work, actual time spent and links to genuine AI transcripts or recordings. Verify reviewers can open the repository and evidence without requesting access. |
