import json
from datetime import UTC, datetime, timedelta

from django.db import connection
from django.utils import timezone

from .models import StatusType

EXAMPLE_LIMIT = 5

# Window functions run before DISTINCT ON, so repeated failures survive the
# reduction to one row per job. Both aggregates and examples share one snapshot.
HANDOFF_SQL = """
WITH per_job AS (
    SELECT DISTINCT ON (job_id) job_id, status_type, timestamp,
           COUNT(*) FILTER (
               WHERE status_type = 'FAILED' AND timestamp >= %(start)s
           ) OVER (PARTITION BY job_id) AS failures
    FROM jobs_jobstatus
    WHERE timestamp < %(end)s
    ORDER BY job_id, timestamp DESC, id DESC
), totals AS (
    SELECT status_type, COUNT(*) AS jobs,
           COUNT(*) FILTER (WHERE failures > 0) AS affected,
           SUM(failures) AS events
    FROM per_job
    GROUP BY status_type
), examples AS (
    SELECT job_id, timestamp
    FROM per_job
    WHERE status_type = 'FAILED' AND failures > 0
    ORDER BY timestamp DESC, job_id DESC
    LIMIT %(limit)s
)
SELECT json_build_object(
    'current', json_object_agg(status_type, jobs),
    'failure_events', COALESCE(SUM(events), 0),
    'affected_jobs', COALESCE(SUM(affected), 0),
    'affected_now', json_object_agg(status_type, affected),
    'open_examples', (
        SELECT json_agg(json_build_object(
            'id', e.job_id, 'name', j.name, 'status_timestamp', e.timestamp
        ) ORDER BY e.timestamp DESC, e.job_id DESC)
        FROM examples e JOIN jobs_job j ON j.id = e.job_id
    )
)::text
FROM totals
"""


def morning_handoff(end: datetime | None = None) -> dict:
    """Summarize the 24 hours before end, excluding events exactly at end."""
    if end is None:
        end = timezone.now()
    if timezone.is_naive(end):
        raise ValueError("The handoff end must be timezone-aware.")
    end = end.astimezone(UTC)
    start = end - timedelta(hours=24)
    with connection.cursor() as cursor:
        cursor.execute(HANDOFF_SQL, {"start": start, "end": end, "limit": EXAMPLE_LIMIT})
        report = json.loads(cursor.fetchone()[0])

    report["start"] = start.isoformat()
    report["end"] = end.isoformat()
    for group in ("current", "affected_now"):
        report[group] = dict.fromkeys(StatusType.values, 0) | (report[group] or {})
    report["open_examples"] = report["open_examples"] or []
    report["truncated"] = report["affected_now"][StatusType.FAILED] > EXAMPLE_LIMIT
    return report
