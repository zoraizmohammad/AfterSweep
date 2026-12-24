#!/usr/bin/env bash
set -euo pipefail

project="aftersweep-test-$$-$RANDOM-$RANDOM"
compose=(docker compose -p "$project" -f docker-compose.yml)

cleanup() {
    local status=$?
    if (( status != 0 )); then
        "${compose[@]}" logs --no-color >&2 || true
    fi
    if ! "${compose[@]}" down --volumes --remove-orphans --rmi local; then
        printf 'Warning: cleanup failed for test project %s. Retry teardown manually.\n' "$project" >&2
    fi
    exit "$status"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

snapshot() {
    # One statement captures both tables at the same PostgreSQL snapshot.
    "${compose[@]}" exec -T db psql -XAt -v ON_ERROR_STOP=1 -U aftersweep -d aftersweep <<'SQL'
SELECT jobs.n, statuses.n, jobs.data, statuses.data
FROM (SELECT count(*) AS n, jsonb_agg(j ORDER BY j.id) AS data FROM jobs_job j) jobs
CROSS JOIN (SELECT count(*) AS n, jsonb_agg(s ORDER BY s.id) AS data FROM jobs_jobstatus s) statuses;
SQL
}

"${compose[@]}" up --build --wait --wait-timeout 90
"${compose[@]}" exec -T backend python manage.py makemigrations --check --dry-run
"${compose[@]}" exec -T backend python manage.py test --noinput
"${compose[@]}" run --rm --no-deps -T mcp python client.py --setup

before=$(snapshot)
IFS='|' read -r job_count status_count _ <<< "$before"
if [[ ! $job_count =~ ^[1-9][0-9]*$ || ! $status_count =~ ^[1-9][0-9]*$ ]]; then
    echo "Expected jobs and status history before MCP reads." >&2
    exit 1
fi

"${compose[@]}" run --rm --no-deps -T mcp python client.py
after=$(snapshot)
if [[ "$before" != "$after" ]]; then
    echo "Job or status data changed during MCP reads." >&2
    exit 1
fi
printf 'PostgreSQL unchanged after MCP reads (%s jobs, %s status rows).\n' "$job_count" "$status_count"
