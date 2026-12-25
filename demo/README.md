# Browser sandbox

[Open AfterSweep on Vercel](https://aftersweep.vercel.app/) or follow the
[90-second walkthrough](walkthrough.md). Only the twelve assets in
`demo/public/` are served. Each tab clones the recorded sweep in memory.
Local edits advance the recorded clock by one second and recompute the
rolling report over retained sample events. The sample table shows eight
rows per page. Reloading or choosing **Reset demo** discards edits.

The MCP explorer always shows the original SDK captures. Its lost reply
is an illustration. It does not send requests to a live agent or MCP server.
The [Docker application](../README.md) provides real signed cursors, transactions,
PostgreSQL persistence, API writes and agent tools. Neither runs a solver.

## Refresh the recording

Run from the repository root with Bash and Docker Compose v2. Skip generation
to serve the exact committed recording. A fresh capture changes IDs or UTC times.

```sh
evidence=$(mktemp -d)
EVIDENCE_DIR="$evidence" bash demo/generate.sh
git diff -- demo/public/data.json
python3 -m http.server 8732 --bind 127.0.0.1 --directory demo/public
```

The generator starts a disposable Compose project with an empty PostgreSQL
volume and seeds eight jobs. It captures every history, the REST list and
handoff, and the two MCP reads via SDK. It resolves reference 102 in the seed
mapping, records one RUNNING event via PATCH and captures again. The reports
use independent cutoffs, so the generator compares their facts and keeps both
timestamps. After those reads it records tool input schemas and a real SDK
creation and replay. REST deletes the job. The late retry fails and the
generator checks that one receipt remains with no job attached. The
sample request ID identifies this disposable example only.

The generator extracts selected measurements at three scales from the
[SQL](../dev/benchmark-results.csv) and [transport](../dev/transport-results.csv)
runs. See [measurement conditions](../dev/performance.md). The [evaluation summary](public/evaluation.js)
is curated from [reviewed observations](../dev/agent-evals.md).

For independent verification, keep the temporary directory path when setting
`EVIDENCE_DIR` to find the optional before.db and after.db JSON row exports.
Compare latest events by timestamp then ID, count failures in each half-open
UTC window and group distinct affected IDs by latest status. Keep exports private.
The generator removes its containers and volume on exit.

With Python Playwright and Chromium installed, check the local site from
a second terminal. These optional tools are separate from `make test`.

```sh
python3 dev/demo_check.py http://127.0.0.1:8732/
```

## Republish only the reviewed assets

Use an authenticated Vercel CLI with the existing `aftersweep` project’s Hobby
scope selected. Check the project and scope before deploying. The staging script
rejects extra entries and symlinks. Review contents for sensitive data too.

```sh
stage=$(bash demo/stage.sh) &&
  diff -r demo/public "$stage/.vercel/output/static" &&
  find "$stage" -type f
```

From that same shell, after review, deploy the [prebuilt output](https://vercel.com/docs/cli/deploy#prebuilt).
Run the following only for the authorized owner of this project.

```sh
(cd "$stage" && vercel project inspect aftersweep)
(cd "$stage" && vercel deploy --prebuilt --prod --project aftersweep)
python3 dev/demo_check.py https://aftersweep.vercel.app/
```

Never link or upload the repository. Only the temporary staging directory contains
the [Vercel output configuration](https://vercel.com/docs/build-output-api/primitives)
and its static root. No functions, databases or runtime environment variables
are needed. This personal, noncommercial portfolio demo uses
[Vercel Hobby](https://vercel.com/docs/plans/hobby) under the
[provider terms](https://vercel.com/legal/terms). Free usage is capped and
service can pause at the limits. Recheck eligibility before changing its use.
