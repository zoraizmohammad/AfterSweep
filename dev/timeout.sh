# Sourced by dev/test.sh in the disposable project only. Delay a real Django
# replay beyond MCP's five-second HTTP deadline, without changing any rows.
hold_replay_lock() {
    "${compose[@]}" exec -T backend python -u - <<'PY'
import os
import time

import psycopg

with psycopg.connect(host="db", dbname=os.environ["POSTGRES_DB"],
                     user=os.environ["POSTGRES_USER"], password=os.environ["POSTGRES_PASSWORD"]) as db:
    db.execute("SET LOCAL lock_timeout = '5s'")
    row = db.execute("""
        SELECT j.id FROM jobs_job j JOIN jobs_creationreceipt r ON r.job_id = j.id
        WHERE r.key = '227fa1ee-6003-40d5-9a6c-4621558b092e'
        FOR UPDATE OF j
    """).fetchone()
    assert row, "Missing retry fixture"
    print("locked")
    deadline = time.monotonic() + 20
    while not db.execute("""
        SELECT EXISTS (SELECT FROM pg_locks
                       WHERE NOT granted AND pg_backend_pid() = ANY(pg_blocking_pids(pid)))
    """).fetchone()[0]:
        if time.monotonic() >= deadline:
            raise TimeoutError("Django never waited for the replay lock")
        time.sleep(0.05)
    # Start the delay only once the backend request has reached PostgreSQL.
    time.sleep(6)
PY
}

hold_replay_lock | {
    read -r ready
    [[ "$ready" == locked ]] || fail "Could not lock the replay job."
    "${client[@]}" --challenge timeout
}
[[ "$(snapshot)" == "$before" ]] || fail "Timed-out replay changed the database."
check_reads --challenge recovered <<< "$receipt_ids"
