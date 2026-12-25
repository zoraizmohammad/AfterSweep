"""Optional PostgreSQL experiment. Run only via the disposable benchmark harness."""

import json
import os
from datetime import UTC, datetime, timedelta
from statistics import median
from time import perf_counter_ns

from django.core import signing
from django.db import connection, transaction

from jobs.handoff import morning_handoff
from jobs.models import CreationReceipt, Job, JobStatus
from jobs.queries import CURSOR_SALT, HISTORY_SALT, job_history, list_jobs
from jobs.test_seed import SWEEP_TIME, build_sweep_fixture
from query_variants import candidate_page, partial_index

N = int(os.environ["SCALE"])
END = datetime(2026, 1, 2, tzinfo=UTC)
START = END - timedelta(days=1)
REPEATS = 5


def emit(**values):
    print(json.dumps(dict(scale=N, **values), separators=(",", ":")), flush=True)


def check_database():
    name = connection.settings_dict["NAME"]
    with connection.cursor() as db:
        db.execute("SELECT current_database(), version(), current_setting('shared_buffers'), "
                   "current_setting('work_mem'), current_setting('max_parallel_workers_per_gather')")
        actual, version, shared, work, parallel = db.fetchone()
    if (not __debug__ or N not in (10_000, 100_000, 1_000_000)
            or not name.startswith("asbench_") or actual != name
            or Job.objects.exists() or JobStatus.objects.exists() or CreationReceipt.objects.exists()):
        raise RuntimeError("Use an empty disposable benchmark database and supported scale.")
    emit(version=version, shared_buffers=shared, work_mem=work, parallel_workers=parallel)


def failed_ids(query):
    ids = []
    cursor = None
    for _ in range(2):
        page = query(status="FAILED", limit=2, cursor=cursor)
        assert all(row["current_status"] == "FAILED" for row in page["results"])
        ids.extend(row["id"] for row in page["results"])
        cursor = page["next_cursor"]
        assert bool(cursor) == (len(ids) == 2)
    assert cursor is None
    return ids


def check_correctness():
    # Use the independent fixed-clock test population, then roll back even the index.
    with transaction.atomic():
        ids = build_sweep_fixture()
        with connection.cursor() as db:
            db.execute("SET CONSTRAINTS ALL IMMEDIATE")
        expected = [ids[r] for r in (104, 102, 105)]
        assert JobStatus.objects.count() == 26 and failed_ids(list_jobs) == expected
        assert Job.objects.filter(pk__in=[ids[101], ids[102]], name="wing-mesh-17").count() == 2
        tied = job_history(ids[107])["results"]
        assert tied[0]["timestamp"] == tied[1]["timestamp"] and tied[0]["id"] > tied[1]["id"]
        assert [e["status_type"] for e in tied[:2]] == ["COMPLETED", "RUNNING"]
        report = morning_handoff(SWEEP_TIME)
        assert report["current"] == dict(PENDING=1, RUNNING=2, COMPLETED=2, FAILED=3)
        assert report["affected_now"] == dict(PENDING=0, RUNNING=1, COMPLETED=1, FAILED=2)
        assert (report["failure_events"], report["affected_jobs"]) == (5, 4)
        assert [j["id"] for j in report["open_examples"]] == expected[:2]
        with partial_index():
            assert failed_ids(list_jobs) == failed_ids(candidate_page) == expected
            assert morning_handoff(SWEEP_TIME) == report
        transaction.set_rollback(True)
    emit(correctness="passed")


def load(distribution, affected, current):
    # Keep jobs identical throughout. Only the status table changes between runs.
    with connection.cursor() as db:
        if distribution == "A":
            db.execute("""
                INSERT INTO jobs_job (id, name, created_at, updated_at)
                SELECT i, 'sweep-' || i, %s + i * interval '1 millisecond', %s - interval '1 hour'
                FROM generate_series(1, %s) i
            """, [START, END, N])
            db.execute("ANALYZE jobs_job")
        else:
            db.execute("TRUNCATE jobs_jobstatus")
        db.execute("""
            INSERT INTO jobs_jobstatus (id, job_id, status_type, timestamp)
            SELECT 3*id-2, id, 'PENDING', created_at FROM jobs_job
            UNION ALL
            SELECT 3*id-1, id, 'FAILED', updated_at - interval '1 hour'
            FROM jobs_job WHERE id > %s AND id <= %s
            UNION ALL
            SELECT 3*id, id, CASE WHEN (CASE WHEN %s THEN id %% 5 = 0 ELSE id <= 10 END)
                THEN 'FAILED' ELSE 'COMPLETED' END, updated_at FROM jobs_job
            UNION ALL
            SELECT 3*%s + i, 1, 'RUNNING', %s + i * interval '1 minute'
            FROM generate_series(1, 60) i
        """, [current, affected, distribution == "C", N, START])
        db.execute("VACUUM ANALYZE jobs_jobstatus")
    count = JobStatus.objects.count()
    assert Job.objects.count() == N and count == 2*N + affected - current + 60
    emit(distribution=distribution, jobs=N, events=count, affected=affected, failed=current)


def summary(samples):
    return dict(min=min(samples), median=median(samples), max=max(samples))


def comparable(result):
    # Django timestamp-signs each token. Compare the authenticated position and scope.
    if not result.get("next_cursor"):
        return result
    salt = HISTORY_SALT if "job" in result else CURSOR_SALT
    return result | {"next_cursor": signing.loads(result["next_cursor"], salt=salt)}


def measure(distribution, operation, query, variant="baseline", **args):
    statements = []

    def capture(execute, sql, params, many, context):
        statements.append((sql, params))
        return execute(sql, params, many, context)

    with connection.execute_wrapper(capture):
        result = query(**args)
    assert len(statements) == 1
    sql, params = statements[0]
    wall, execution = [], []
    with connection.cursor() as db:
        for _ in range(REPEATS):
            start = perf_counter_ns()
            response = query(**args)
            wall.append((perf_counter_ns() - start) / 1e6)
            assert comparable(response) == comparable(result)
            db.execute("EXPLAIN (ANALYZE, BUFFERS, TIMING OFF, FORMAT JSON) " + sql, params)
            plan = db.fetchone()[0][0]
            execution.append(plan["Execution Time"])
    size = len(json.dumps(result, ensure_ascii=False, separators=(",", ":")).encode())
    emit(distribution=distribution, variant=variant, operation=operation, queries=len(statements),
         wall_ms=summary(wall), db_ms=summary(execution), bytes=size, plan=plan)
    return result


def check_page(page, ids, failed, scope=None):
    rows = page["results"]
    assert [row["id"] for row in rows] == list(ids)
    for row in rows:
        assert row["current_status"] == ("FAILED" if row["id"] in failed else "COMPLETED")
    if ids[-1] == failed[-1] and scope == "FAILED":
        assert page["next_cursor"] is None
    else:
        stamp, pk, status = signing.loads(page["next_cursor"], salt=CURSOR_SALT)
        assert (stamp, pk, status) == (rows[-1]["created_at"], ids[-1], scope)


def benchmark(dist):
    failed = range(N, 0, -5) if dist == "C" else range(10, 0, -1)
    affected = {"A": max(10, N // 10000), "B": N // 2, "C": len(failed)}[dist]
    load(dist, affected, len(failed))
    for limit in (25, 50):
        page = measure(dist, f"page{limit}", list_jobs, limit=limit)
        check_page(page, range(N, N-limit, -1), failed)
    # Construct the known boundary directly. No offsets or page walking in the timing.
    pk = N // 10 + 1
    stamp = START + timedelta(milliseconds=pk)
    token = signing.dumps([stamp.isoformat(), pk, None], salt=CURSOR_SALT)
    deep = measure(dist, "deep50", list_jobs, limit=50, cursor=token)
    check_page(deep, range(pk-1, pk-51, -1), failed)
    history = measure(dist, "history", job_history, job_id=1)
    assert history["job"]["current_status"] == ("FAILED" if 1 in failed else "COMPLETED")
    assert [e["id"] for e in history["results"]] == [3, *range(3*N+60, 3*N+36, -1)]
    assert len(job_history(1, cursor=history["next_cursor"])["results"]) == 25

    report = measure(dist, "handoff", morning_handoff, end=END)
    assert report["current"] == dict(PENDING=0, RUNNING=0, COMPLETED=N-len(failed), FAILED=len(failed))
    assert report["affected_now"] == dict(PENDING=0, RUNNING=0, COMPLETED=affected-len(failed), FAILED=len(failed))
    assert report["failure_events"] == report["affected_jobs"] == affected
    assert report["truncated"] and [j["id"] for j in report["open_examples"]] == list(failed[:5])

    base = measure(dist, "failed", list_jobs, status="FAILED")
    check_page(base, failed[:25], failed, "FAILED")
    with partial_index():
        for variant, query in (("index", list_jobs), ("candidate", candidate_page)):
            page = measure(dist, "failed", query, variant, status="FAILED")
            assert comparable(page) == comparable(base)
            if page["next_cursor"]:
                more = query(status="FAILED", cursor=page["next_cursor"])
                check_page(more, failed[25:50], failed, "FAILED")
    emit(distribution=dist, validation="passed")


check_database()
check_correctness()
for distribution in "ABC":
    benchmark(distribution)
