"""FAILED-filter experiments for the disposable benchmark database only."""

from contextlib import contextmanager

from django.core import signing
from django.db import connection
from django.db.models.fields.tuple_lookups import TupleLessThan

from jobs.models import Job, JobStatus, StatusType
from jobs.queries import CURSOR_SALT, _decode_cursor, _validate_limit, job_data


@contextmanager
def partial_index():
    with connection.cursor() as db:
        db.execute("""
            CREATE INDEX bench_failed_ids ON jobs_jobstatus (job_id)
            WHERE status_type = 'FAILED'
        """)
        try:
            db.execute("ANALYZE jobs_jobstatus")
            yield
        finally:
            db.execute("DROP INDEX bench_failed_ids")


def candidate_page(*, limit=25, status="FAILED", cursor=None):
    """Use historical failures as candidates, then verify the latest event."""
    _validate_limit(limit)
    if status != StatusType.FAILED:
        raise ValueError("This experiment only supports FAILED.")
    candidates = JobStatus.objects.filter(status_type=status).values("job_id").distinct()
    jobs = Job.objects.filter(pk__in=candidates).with_current_status().filter(
        current_status=status
    ).order_by("-created_at", "-id")
    if cursor is not None:
        created, pk, scope = _decode_cursor(cursor, CURSOR_SALT)
        if scope != status:
            raise ValueError("Expected a FAILED cursor.")
        jobs = jobs.filter(TupleLessThan(("created_at", "id"), (created, pk)))

    page = list(jobs[: limit + 1])
    token = None
    if len(page) > limit:
        page.pop()
        last = page[-1]
        token = signing.dumps([last.created_at.isoformat(), last.pk, status], salt=CURSOR_SALT)
    return {"results": [job_data(job) for job in page], "next_cursor": token}
