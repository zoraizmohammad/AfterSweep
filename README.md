# AfterSweep

> Which jobs from my overnight simulation sweep still need attention?

AfterSweep will help engineers review a sweep in a dashboard or ask an AI agent
to summarize it. Both will use the same job records and status history.

The dashboard will show each job’s latest status and let engineers create jobs,
record status changes and delete jobs. A Model Context Protocol (MCP) server
will limit how much data an agent receives at once and guard against accidental
changes. A skill will guide the agent through the overnight review.

## Project status

Only the development workflow is in place. There is no application to run yet.
See [the handoff](handoff.md) for progress and remaining work, and
[the contributor guide](AGENTS.md) for roles, checks and Git conventions.

## Optional alerts for development questions

The watcher polls `handoff.md` every five seconds for unresolved questions.
It uses only the Python 3.9+ standard library and runs separately from the
application, Docker and `make test`.

From the repository root, start one watcher per checkout in a separate terminal.
The default is a terminal-only dry run.

```sh
python3 dev/watch.py
```

Use `--once` to check once and exit, or press Ctrl-C to stop polling. To opt in
to live alerts, add `--macos`, `--pushover` or both. For Pushover, enter your app
token and then your user key only at the hidden terminal prompts. Never commit
credentials or paste them into chat. Alerts include only the question ID, phase
and category. If delivery fails, the alert falls back to the terminal.

Each mode selects at most one question per 60 seconds. Other unresolved
questions stay eligible. The watcher records IDs before delivery, so it won't
retry a failed alert after a restart. Each checkout keeps separate dry and live
histories in `~/.local/state/aftersweep/`. A dry run won't suppress a live alert.

Run the watcher tests independently with
`python3 -m unittest discover -s dev -p 'test_watch.py'`.
