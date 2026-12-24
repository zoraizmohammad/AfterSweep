# AfterSweep

> Which jobs from my overnight simulation sweep still need attention?

AfterSweep will help engineers review a sweep in a dashboard or ask an AI agent
to summarize it. Both will use the same job records and status history.

The dashboard will show each job’s latest status and let engineers create jobs,
record status changes and delete jobs. A Model Context Protocol (MCP) server
will limit how much data an agent receives at once and guard against accidental
changes. A skill will guide the agent through the overnight review.

## Review environment

From a clean checkout with Make, Bash, Docker and Docker Compose v2, run

```sh
make test
```

This builds the images, starts an isolated PostgreSQL database, applies Django
migrations and checks for missing migrations. It runs Django's tests against
PostgreSQL, including rollback between the job and status inserts. A containerized
client checks database access through Django, initializes an MCP session and verifies that
the tool list is empty. Tests publish no host ports and remove their own
containers, network and database on exit. No host language runtime, `.env`,
seed data, model or key is required.

| Working environment | Effect |
| --- | --- |
| `make build` | Build the Django and MCP images. |
| `make up` | Start the local services and wait for readiness. |
| `make stop` | Stop the services. |
| `make clean` | Remove the working containers and network while keeping the database volume. |

After startup, open [Django health](http://127.0.0.1:8000/health/) to check
PostgreSQL. The MCP endpoint is `http://127.0.0.1:8001/mcp`. The server and
client share one image with MCP SDK 1.26.0. Job listing, MCP tools, the skill,
sample data and the dashboard are still pending.

## Create a job

With `make up` running, send a JSON object containing only a name.

```sh
curl -i http://127.0.0.1:8000/api/jobs/ \
  -H 'Content-Type: application/json' \
  -d '{"name":"  Wing sweep  "}'
```

HTTP 201 returns the job's `id`, trimmed `name` (`Wing sweep`), `created_at`,
`updated_at` and `current_status` (`PENDING`). The job and its initial history
entry commit together. Reusing a name creates a distinct job.

Names must contain 1–120 characters after trimming. Invalid JSON, invalid names
and extra fields (including an initial status) return 400. Use `application/json`
to avoid a 415 response.

## Change status or delete a job

Use the ID returned by POST to target a single job, even if names repeat.
These actions are available only through the dashboard's REST API.

| Request | Result |
| --- | --- |
| `PATCH /api/jobs/<id>/` with JSON `{"status_type":"COMPLETED"}` | HTTP 200 with the refreshed job in the same format as POST. |
| `DELETE /api/jobs/<id>/` | HTTP 204 with an empty body. The job and its entire history are removed. |

PATCH accepts only `status_type`. Use `PENDING`, `RUNNING`, `COMPLETED` or
`FAILED`. Each accepted request adds an event, even when the state repeats.
The latest timestamp determines the current status. The larger event ID wins
when timestamps tie. Invalid input returns 400 and missing jobs return 404,
both with a JSON `error` message.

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
