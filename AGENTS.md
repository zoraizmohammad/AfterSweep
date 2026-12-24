# Working on AfterSweep

Help an engineer answer “Which jobs from my overnight simulation sweep still need attention?”
Build from scratch here. Preserve existing work. Never import a starter kit, prompt files or the assignment PDF.

## Each prompt

1. Read this file and [handoff.md](handoff.md). Inspect the working tree and Git state.
2. Have the independent judge define acceptance checks and expected results before coding.
3. Break the current request into steps. The sole orchestrator assigns distinct files to each worker and delegates independent steps in parallel when useful.
4. Implement only the requested scope. Workers check their changes and report evidence, decisions and risks.
5. The orchestrator integrates and inspects the actual diff. Run relevant checks and have the judge evaluate the result. The original implementation owner fixes defects, then the judge reruns the same check.
6. At the end of each phase the judge adds a fresh challenge, runs regressions and issues **PASS**, **FAIL** or **BLOCKED** with supporting evidence.
7. Only the orchestrator updates the handoff with outcomes, ownership, checks, remaining risks and any fallback. Inspect staged changes, commit verified work locally and stop until the next prompt.

## Delegation

Use the [project roles](.codex/agents/). If custom roles are unavailable, delegate ordinary tasks with the same instructions. Record any sequential fallback and why it was necessary.

| Role | Responsibility |
| --- | --- |
| `infrastructure` | Dockerfiles, Compose, Make and development environment |
| `django_postgres` | Job records, status history, REST API, migrations and seed data |
| `mcp_skill` | Bounded MCP reads, safe writes and the installable skill |
| `frontend_product` | Dashboard, interaction states and user guidance |
| `independent_judge` | Independent acceptance tests and benchmarks exclusively. Never fix production code. |

Engineers own their component tests. Workers never delegate, integrate, edit the handoff, stage or commit.

## Git

- Only the orchestrator stages and commits. Review `git diff --cached` and run `git diff --cached --check` before each commit.
- Group related changes into coherent commits without a quota. Write short, specific, natural subjects in sentence case describing the actual change.
- Omit conventional prefixes, emoji, unnecessary scopes, prompt numbers and generic AI titles. Include a body only to explain a meaningful decision, tradeoff or problem.
- Never fabricate authorship, timestamps, mistakes or AI transcripts. Never rewrite history or push externally.
