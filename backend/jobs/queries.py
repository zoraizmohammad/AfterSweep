from datetime import UTC, datetime

from django.core import signing
from django.core.exceptions import ValidationError
from django.db.models.fields.tuple_lookups import TupleLessThan

from .models import Job, StatusType

CURSOR_SALT = "aftersweep.jobs.list.v1"


def job_data(job: Job) -> dict:
    return {
        "id": job.id,
        "name": job.name,
        "created_at": job.created_at.isoformat(),
        "updated_at": job.updated_at.isoformat(),
        "current_status": job.current_status,
    }


def _encode_cursor(job, status):
    return signing.dumps([job.created_at.isoformat(), job.pk, status], salt=CURSOR_SALT)


def _decode_cursor(cursor):
    if not isinstance(cursor, str) or not 1 <= len(cursor) <= 256 or not cursor.isascii():
        raise ValidationError("Invalid cursor.")
    try:
        timestamp, pk, status = signing.loads(cursor, salt=CURSOR_SALT)
        created_at = datetime.fromisoformat(timestamp)
    except (signing.BadSignature, ValueError, TypeError) as exc:
        raise ValidationError("Invalid cursor.") from exc
    if (
        created_at.tzinfo != UTC
        or created_at.isoformat() != timestamp
        or type(pk) is not int
        or not 1 <= pk < 2**63
        or (status is not None and status not in StatusType.values)
    ):
        raise ValidationError("Invalid cursor.")
    return created_at, pk, status


def list_jobs(*, limit: int = 25, status: str | None = None, cursor: str | None = None) -> dict:
    if type(limit) is not int or not 1 <= limit <= 50:
        raise ValidationError("Limit must be an integer from 1 to 50.")
    if status is not None and status not in StatusType.values:
        raise ValidationError(f"Expected status to be one of {', '.join(StatusType.values)}.")

    jobs = Job.objects.with_current_status().order_by("-created_at", "-id")
    if cursor is not None:
        created_at, pk, saved_status = _decode_cursor(cursor)
        if status is not None and status != saved_status:
            raise ValidationError("Status does not match the cursor.")
        status = saved_status
        # A single row comparison lets PostgreSQL seek directly into the ordered index.
        jobs = jobs.filter(TupleLessThan(("created_at", "id"), (created_at, pk)))
    if status is not None:
        jobs = jobs.filter(current_status=status)

    page = list(jobs[: limit + 1])
    next_cursor = None
    if len(page) > limit:
        page.pop()
        next_cursor = _encode_cursor(page[-1], status)
    return {"results": [job_data(job) for job in page], "next_cursor": next_cursor}
