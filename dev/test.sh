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
    # Always count every row. Only the first write comparison omits the authorized addition.
    "${compose[@]}" exec -T db psql -XAt -F "$separator" -v ON_ERROR_STOP=1 \
        -v omit_write="${1:-false}" -U aftersweep -d aftersweep <<'SQL'
WITH added AS (
    SELECT r.key, r.job_id
    FROM jobs_creationreceipt r JOIN jobs_job j ON j.id = r.job_id
    JOIN jobs_jobstatus s ON s.job_id = j.id
    WHERE :omit_write AND r.key = '227fa1ee-6003-40d5-9a6c-4621558b092d' AND j.name = 'mcp-wing-23'
    GROUP BY r.key, r.job_id
    HAVING count(*) = 1 AND bool_and(s.status_type = 'PENDING')
), stamps AS (
    SELECT id AS job_id, created_at AS stamp FROM jobs_job
    UNION ALL SELECT id, updated_at FROM jobs_job
    UNION ALL SELECT job_id, timestamp FROM jobs_jobstatus
)
SELECT (SELECT count(*) FROM jobs_job), (SELECT count(*) FROM jobs_jobstatus),
       (SELECT count(*) FROM jobs_creationreceipt),
       (SELECT json_object_agg(reference, job_id ORDER BY reference) FROM jobs_demojob),
       (SELECT string_agg(stamp::text, ',' ORDER BY reference, stamp)
        FROM stamps JOIN jobs_demojob USING (job_id)),
       jsonb_build_array(jobs.original, statuses.original), jobs.data, statuses.data,
       (SELECT jsonb_agg(r ORDER BY r.key) FROM jobs_creationreceipt r WHERE r.key NOT IN (SELECT key FROM added))
FROM (
    SELECT jsonb_agg(j ORDER BY j.id) AS data,
           jsonb_agg(j ORDER BY j.id) FILTER (WHERE d.job_id IS NULL) AS original
    FROM jobs_job j LEFT JOIN jobs_demojob d ON d.job_id = j.id
    WHERE j.id NOT IN (SELECT job_id FROM added)
) jobs CROSS JOIN (
    SELECT jsonb_agg(s ORDER BY s.id) AS data,
           jsonb_agg(s ORDER BY s.id) FILTER (WHERE d.job_id IS NULL) AS original
    FROM jobs_jobstatus s LEFT JOIN jobs_demojob d USING (job_id)
    WHERE s.job_id NOT IN (SELECT job_id FROM added)
) statuses;
SQL
}

client=("${compose[@]}" run --rm --no-deps -T mcp python client.py)
check_reads() {
    local after
    "${client[@]}" "$@"
    after=$(snapshot)
    [[ "$before" == "$after" ]] || fail "Job, status, receipt or demo mapping changed during MCP checks."
    printf 'PostgreSQL unchanged (%s jobs, %s status rows, %s receipts).\n' "$job_count" "$status_count" "$receipts"
}

"${compose[@]}" up --build --wait --wait-timeout 90
"${compose[@]}" exec -T backend python manage.py makemigrations --check --dry-run
"${compose[@]}" exec -T backend python manage.py test --noinput
"${compose[@]}" exec -T mcp python -m unittest test_handoff
"${client[@]}" --setup
"${compose[@]}" exec -T mcp python - < dev/frontend_smoke.py
before=$(snapshot)
IFS="$separator" read -r job_count status_count receipts mapping stamps original _ <<< "$before"
[[ "$job_count:$status_count:$receipts:$mapping" == 26:30:0: ]] || fail "Expected 26 jobs, 30 events and no receipts before seed."
check_reads

for pass in 1 2; do
    "${compose[@]}" exec -T backend python manage.py seed_sweep
    before=$(snapshot)
    IFS="$separator" read -r job_count status_count receipts mapping stamps retained _ <<< "$before"
    [[ "$job_count:$status_count:$receipts" == 34:56:0 ]] || fail "Expected 34 jobs, 56 events and no receipts after seed."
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

IFS="$separator" read -r _ _ _ baseline <<< "$before"
"${client[@]}" --write
after=$(snapshot true)
IFS="$separator" read -r job_count status_count receipts retained <<< "$after"
[[ "$job_count:$status_count:$receipts" == 35:57:1 ]] || fail "Expected 35 jobs, 57 events and one receipt after creation."
[[ "$retained" == "$baseline" ]] || fail "Expected only the authorized job, its PENDING event and its receipt."
echo "Verified one new PENDING job and receipt. All previous rows and demo IDs unchanged."

# Match each receipt to its own job and complete event sequence. The two
# same-name jobs make a name-only check insufficient for a lost response.
"${client[@]}" --challenge submit
before=$(snapshot)
IFS="$separator" read -r job_count status_count receipts _ <<< "$before"
[[ "$job_count:$status_count:$receipts" == 39:63:4 ]] || fail "Unexpected challenge population."
db=("${compose[@]}" exec -T db psql -XAt -v ON_ERROR_STOP=1 -U aftersweep -d aftersweep)
receipt_ids=$("${db[@]}" <<'SQL'
WITH expected(suffix, name, history) AS (
    VALUES ('092d', 'mcp-wing-23', 'PENDING,RUNNING'),
           ('092e', 'mcp-twin', 'PENDING'),
           ('092f', 'mcp-concurrent', 'PENDING'),
           ('0930', 'mcp-twin', 'PENDING')
)
SELECT json_object_agg(r.key, r.job_id)
FROM expected e
JOIN jobs_creationreceipt r ON r.key = ('227fa1ee-6003-40d5-9a6c-4621558b' || e.suffix)::uuid
JOIN jobs_job j ON j.id = r.job_id AND j.name = e.name
WHERE (SELECT string_agg(status_type, ',' ORDER BY timestamp, id)
       FROM jobs_jobstatus WHERE job_id = j.id) = e.history
HAVING count(DISTINCT r.job_id) = 4
   AND min(r.job_id) FILTER (WHERE e.suffix = '092e') < min(r.job_id) FILTER (WHERE e.suffix = '0930');
SQL
)
[[ -n "$receipt_ids" ]] || fail "Invalid receipt links, job names or status histories."
check_reads --challenge verify <<< "$receipt_ids"

"${client[@]}" --challenge delete
before=$(snapshot)
IFS="$separator" read -r job_count status_count receipts _ <<< "$before"
[[ "$job_count:$status_count:$receipts" == 38:61:4 ]] || fail "Expected deletion of one job and two events."
deleted=$("${db[@]}" -v links="$receipt_ids" <<'SQL'
SELECT job_id IS NULL
   AND NOT EXISTS (SELECT FROM jobs_job WHERE id = (:'links'::json ->> r.key::text)::bigint)
   AND NOT EXISTS (SELECT FROM jobs_jobstatus WHERE job_id = (:'links'::json ->> r.key::text)::bigint)
FROM jobs_creationreceipt r WHERE key = '227fa1ee-6003-40d5-9a6c-4621558b092d';
SQL
)
[[ "$deleted" == t ]] || fail "Expected only an unlinked receipt for the deleted job."
check_reads --challenge late
source dev/timeout.sh
