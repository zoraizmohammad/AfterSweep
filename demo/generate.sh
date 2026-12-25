#!/usr/bin/env bash
# Run from the repository root. Publish only demo/public.
set -euo pipefail
project="as-demo-$$-$RANDOM-$RANDOM"
compose=(docker compose -p "$project" -f docker-compose.yml)
tmp=$(mktemp demo/data.XXXXXXXX)
cleanup() {
    local status=$?
    rm -f "$tmp"
    if ! "${compose[@]}" down --volumes --rmi local; then
        echo "Check cleanup of $project" >&2
        if (( status == 0 )); then status=1; fi
    fi
    exit "$status"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

sql() {
    "${compose[@]}" exec -T db psql -XAt -v ON_ERROR_STOP=1 -U aftersweep -d aftersweep -c "$1"
}

# Optional independent review evidence stays outside the deployment output.
evidence() {
    if [[ -n ${EVIDENCE_DIR:-} ]]; then
        sql 'SELECT jsonb_build_array(
            (SELECT jsonb_agg(j ORDER BY id) FROM jobs_job j),
            (SELECT jsonb_agg(s ORDER BY id) FROM jobs_jobstatus s),
            (SELECT jsonb_agg(d ORDER BY reference) FROM jobs_demojob d))' > "$EVIDENCE_DIR/$1.db"
    fi
}

"${compose[@]}" up --build --wait --wait-timeout 90 db backend mcp
[[ $(sql 'SELECT count(*) FROM jobs_job') == 0 ]]
"${compose[@]}" exec -T backend python manage.py seed_sweep
job=$(sql 'SELECT job_id FROM jobs_demojob WHERE reference = 102')
[[ $job =~ ^[1-9][0-9]*$ ]]
evidence before
"${compose[@]}" exec -T mcp sh -c 'cat > /tmp/recorded.py' < demo/recorded.py
"${compose[@]}" exec -T mcp sh -c 'cat > /tmp/benchmark-results.csv' < dev/benchmark-results.csv
"${compose[@]}" exec -T mcp sh -c 'cat > /tmp/transport-results.csv' < dev/transport-results.csv
"${compose[@]}" exec -T -e PYTHONPATH=/tmp mcp python - "$job" < demo/capture.py > "$tmp"
# The recorded SDK write was replayed, deleted via REST, then retried too late.
[[ $(sql 'SELECT count(*), count(job_id) FROM jobs_creationreceipt') == "1|0" ]]
[[ $(sql 'SELECT count(*) FROM jobs_job') == 8 ]]
evidence after
chmod 644 "$tmp"
mv "$tmp" demo/public/data.json
