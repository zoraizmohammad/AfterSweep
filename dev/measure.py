"""Optional demo check. Pipe to manage.py shell after seeding a disposable database."""

import json
from datetime import UTC, datetime, timedelta

from django.db import connection, transaction

from jobs.handoff import morning_handoff
from jobs.models import DemoJob, Job, JobStatus
from jobs.queries import list_jobs


def nodes(plan):
    yield plan
    for child in plan.get("Plans", []):
        yield from nodes(child)


def measure(label, operation, **kwargs):
    statements = []

    def capture(execute, sql, params, many, context):
        statements.append((sql, params))
        return execute(sql, params, many, context)

    with connection.execute_wrapper(capture):
        result = operation(**kwargs)
    size = len(json.dumps(result, ensure_ascii=False, separators=(",", ":")).encode())
    print(f"{label}: {len(statements)} SQL, {size} compact UTF-8 JSON bytes")
    assert len(statements) == 1
    sql, params = statements[0]
    # One instrumented replay after the original read. Excludes network and client time.
    with connection.cursor() as cursor:
        cursor.execute("EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + sql, params)
        summary = cursor.fetchone()[0][0]
    plan = summary["Plan"]
    print(f"Execution {summary['Execution Time']} ms, shared blocks "
          f"{plan['Shared Hit Blocks']} hit / {plan['Shared Read Blocks']} read, "
          f"local blocks {plan['Local Hit Blocks']} hit / {plan['Local Read Blocks']} read")
    for node in nodes(plan):
        print(node["Node Type"], node.get("Index Name", node.get("Relation Name", "")),
              f"rows/loop={node['Actual Rows']} loops={node['Actual Loops']}",
              node.get("Index Cond", ""))
    return result


with transaction.atomic():
    with connection.cursor() as cursor:
        cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
    ids = dict(DemoJob.objects.values_list("reference", "job_id"))
    assert len(ids) == Job.objects.count() == 8 and JobStatus.objects.count() == 26, (
        "Use a disposable database with only the eight demo jobs."
    )
    # Reference 106 was created exactly one hour before the seed anchor.
    end = Job.objects.get(pk=ids[106]).created_at + timedelta(hours=1)
    page = measure("Default page", list_jobs)
    failed = measure("Failed page", list_jobs, status="FAILED")
    report = measure("Handoff", morning_handoff, end=end)

    assert page["next_cursor"] is failed["next_cursor"] is None
    assert [j["id"] for j in page["results"]] == [
        ids[r] for r in (106, 104, 108, 107, 103, 102, 101, 105)
    ]
    assert failed["results"] == [j for j in page["results"] if j["current_status"] == "FAILED"]
    assert [j["id"] for j in failed["results"]] == [ids[r] for r in (104, 102, 105)]
    assert report["current"] == dict(PENDING=1, RUNNING=2, COMPLETED=2, FAILED=3)
    assert report["affected_now"] == dict(PENDING=0, RUNNING=1, COMPLETED=1, FAILED=2)
    assert (report["failure_events"], report["affected_jobs"]) == (5, 4)
    assert [j["id"] for j in report["open_examples"]] == [ids[104], ids[102]]
    assert report["truncated"] is False
    print("Verified 8 jobs and 26 events at", end.isoformat())


# Shadow Django's tables on this connection only. Explicit IDs avoid sequence use.
with transaction.atomic():
    with connection.cursor() as cursor:
        cursor.execute("""
            CREATE TEMP TABLE jobs_job (LIKE public.jobs_job INCLUDING INDEXES) ON COMMIT DROP;
            CREATE TEMP TABLE jobs_jobstatus (LIKE public.jobs_jobstatus INCLUDING INDEXES) ON COMMIT DROP;
            INSERT INTO pg_temp.jobs_job (id, name, created_at, updated_at)
            SELECT n, 'sweep-' || n, stamp, stamp + interval '1 second'
            FROM generate_series(1, 10000) AS n
            CROSS JOIN LATERAL (SELECT timestamptz '2026-01-01 00:00Z' + n * interval '1 second') t(stamp);
            INSERT INTO pg_temp.jobs_jobstatus (id, job_id, status_type, timestamp)
            SELECT id*2-1, id, 'PENDING', created_at FROM pg_temp.jobs_job
            UNION ALL
            SELECT id*2, id, CASE WHEN id % 1000 = 0 THEN 'FAILED' ELSE 'COMPLETED' END,
                   updated_at FROM pg_temp.jobs_job;
            ANALYZE pg_temp.jobs_job;
            ANALYZE pg_temp.jobs_jobstatus;
        """)
    assert Job.objects.count() == 10000 and JobStatus.objects.count() == 20000
    for limit in (1, 50):
        page = measure(f"Limit {limit}", list_jobs, limit=limit)
        assert [j["id"] for j in page["results"]] == list(range(10000, 10000 - limit, -1))

    # The cost of obtaining the cursor is separate from the measured deep page.
    token = None
    for top in range(10000, 1000, -50):
        page = list_jobs(limit=50, cursor=token)
        assert [j["id"] for j in page["results"]] == list(range(top, top - 50, -1))
        token = page["next_cursor"]
    deep = measure("After 9000", list_jobs, limit=50, cursor=token)
    assert [j["id"] for j in deep["results"]] == list(range(1000, 950, -1))
    failed = measure("Rare failures", list_jobs, limit=50, status="FAILED")
    expected = list(range(10000, 0, -1000))
    assert failed["next_cursor"] is None and [j["id"] for j in failed["results"]] == expected
    report = measure("Synthetic handoff", morning_handoff, end=datetime(2026, 1, 1, 3, tzinfo=UTC))
    assert report["current"] == dict(PENDING=0, RUNNING=0, COMPLETED=9990, FAILED=10)
    assert report["affected_now"] == dict(PENDING=0, RUNNING=0, COMPLETED=0, FAILED=10)
    assert report["failure_events"] == report["affected_jobs"] == 10
    assert report["truncated"] and [j["id"] for j in report["open_examples"]] == expected[:5]
    print("Verified 10,000 temporary jobs and 20,000 events")
