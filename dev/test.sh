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

fail() {
    echo "$1" >&2
    exit 1
}

# JSON escapes this control character even when it occurs in a job name.
separator=$'\x1f'
snapshot() {
    "${compose[@]}" exec -T db psql -XAt -F "$separator" -v ON_ERROR_STOP=1 -U aftersweep -d aftersweep <<'SQL'
WITH stamps AS (
    SELECT id AS job_id, created_at AS stamp FROM jobs_job
    UNION ALL SELECT id, updated_at FROM jobs_job
    UNION ALL SELECT job_id, timestamp FROM jobs_jobstatus
)
SELECT jobs.n, statuses.n,
       (SELECT json_object_agg(reference, job_id ORDER BY reference) FROM jobs_demojob),
       (SELECT string_agg(stamp::text, ',' ORDER BY reference, stamp)
        FROM stamps JOIN jobs_demojob USING (job_id)),
       jsonb_build_array(jobs.original, statuses.original), jobs.data, statuses.data
FROM (
    SELECT count(*) AS n, jsonb_agg(j ORDER BY j.id) AS data,
           jsonb_agg(j ORDER BY j.id) FILTER (WHERE d.job_id IS NULL) AS original
    FROM jobs_job j LEFT JOIN jobs_demojob d ON d.job_id = j.id
) jobs CROSS JOIN (
    SELECT count(*) AS n, jsonb_agg(s ORDER BY s.id) AS data,
           jsonb_agg(s ORDER BY s.id) FILTER (WHERE d.job_id IS NULL) AS original
    FROM jobs_jobstatus s LEFT JOIN jobs_demojob d USING (job_id)
) statuses;
SQL
}

client=("${compose[@]}" run --rm --no-deps -T mcp python client.py)
check_reads() {
    local after
    "${client[@]}" "$@"
    after=$(snapshot)
    [[ "$before" == "$after" ]] || fail "Job, status or demo mapping changed during MCP reads."
    printf 'PostgreSQL unchanged after MCP reads (%s jobs, %s status rows).\n' "$job_count" "$status_count"
}

"${compose[@]}" up --build --wait --wait-timeout 90
"${compose[@]}" exec -T backend python manage.py makemigrations --check --dry-run
"${compose[@]}" exec -T backend python manage.py test --noinput
"${client[@]}" --setup
before=$(snapshot)
IFS="$separator" read -r job_count status_count mapping stamps original _ <<< "$before"
[[ "$job_count:$status_count:$mapping" == 26:30: ]] || fail "Expected 26 jobs and 30 events before seed."
check_reads

for pass in 1 2; do
    "${compose[@]}" exec -T backend python manage.py seed_sweep
    before=$(snapshot)
    IFS="$separator" read -r job_count status_count mapping stamps retained _ <<< "$before"
    [[ "$job_count:$status_count" == 34:56 ]] || fail "Expected 34 jobs and 56 events after seed."
    [[ "$retained" == "$original" ]] || fail "Seed changed the original jobs or history."

    # Compare both job timestamps and every event, independently of replacement event IDs.
    IFS=, read -ra times <<< "$stamps"
    [[ ${#times[@]} == 42 ]] || fail "Expected timestamps for eight demo jobs and 26 events."
    if (( pass == 1 )); then
        first_mapping=$mapping
        first_times=("${times[@]}")
    else
        [[ "$mapping" == "$first_mapping" ]] || fail "Reseeding changed demo IDs."
        for i in "${!times[@]}"; do
            [[ "${times[i]}" != "${first_times[i]}" ]] || fail "Reseeding did not refresh every demo timestamp."
        done
        echo "Reseed preserved demo IDs and refreshed all 42 timestamps."
    fi
    check_reads --mixed <<< "$mapping"
done
