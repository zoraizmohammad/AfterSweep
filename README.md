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
