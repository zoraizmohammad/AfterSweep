from datetime import UTC, datetime

from django.contrib.postgres.expressions import ArraySubquery
from django.core import signing
from django.core.exceptions import ValidationError
from django.db.models import OuterRef
from django.db.models.fields.tuple_lookups import TupleLessThan
from django.db.models.functions import JSONObject

from .models import Job, JobStatus, StatusType

CURSOR_SALT = "aftersweep.jobs.list.v1"
HISTORY_SALT = "aftersweep.jobs.history.v1"


def job_data(job: Job) -> dict:
    return {
        "id": job.id,
        "name": job.name,
        "created_at": job.created_at.isoformat(),
        "updated_at": job.updated_at.isoformat(),
        "current_status": job.current_status,
    }


def _validate_limit(limit):
    if type(limit) is not int or not 1 <= limit <= 50:
        raise ValidationError("Limit must be an integer from 1 to 50.")


def _decode_cursor(cursor, salt):
    if not isinstance(cursor, str) or not 1 <= len(cursor) <= 256 or not cursor.isascii():
        raise ValidationError("Invalid cursor.")
    try:
        timestamp, pk, scope = signing.loads(cursor, salt=salt)
        instant = datetime.fromisoformat(timestamp)
    except (signing.BadSignature, ValueError, TypeError) as exc:
        raise ValidationError("Invalid cursor.") from exc
    if (
        instant.tzinfo != UTC
        or instant.isoformat() != timestamp
        or type(pk) is not int
        or not 1 <= pk < 2**63
    ):
        raise ValidationError("Invalid cursor.")
    return instant, pk, scope


def list_jobs(*, limit: int = 25, status: str | None = None, cursor: str | None = None) -> dict:
    _validate_limit(limit)
    if status is not None and status not in StatusType.values:
        raise ValidationError(f"Expected status to be one of {', '.join(StatusType.values)}.")

    jobs = Job.objects.with_current_status().order_by("-created_at", "-id")
    if cursor is not None:
        created_at, pk, saved_status = _decode_cursor(cursor, CURSOR_SALT)
        if saved_status is not None and saved_status not in StatusType.values:
            raise ValidationError("Invalid cursor.")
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
        last = page[-1]
        next_cursor = signing.dumps([last.created_at.isoformat(), last.pk, status], salt=CURSOR_SALT)
    return {"results": [job_data(job) for job in page], "next_cursor": next_cursor}


def job_history(job_id: int, *, limit: int = 25, cursor: str | None = None) -> dict:
    _validate_limit(limit)
    events = JobStatus.objects.filter(job_id=OuterRef("pk")).order_by("-timestamp", "-id")
    if cursor is not None:
        timestamp, pk, owner = _decode_cursor(cursor, HISTORY_SALT)
        if type(owner) is not int or owner != job_id:
            raise ValidationError("Cursor does not match the job.")
        events = events.filter(TupleLessThan(("timestamp", "id"), (timestamp, pk)))

    # Keep the current status and the bounded history page in one statement snapshot.
    page = events.values(event=JSONObject(id="id", status_type="status_type", timestamp="timestamp"))
    job = Job.objects.with_current_status().annotate(
        events=ArraySubquery(page[: limit + 1])
    ).get(pk=job_id)
    next_cursor = None
    if len(job.events) > limit:
        job.events.pop()
        last = job.events[-1]
        # PostgreSQL omits trailing fractional zeros in JSON timestamps.
        timestamp = datetime.fromisoformat(last["timestamp"]).isoformat()
        next_cursor = signing.dumps([timestamp, last["id"], job_id], salt=HISTORY_SALT)
    return {"job": job_data(job), "results": job.events, "next_cursor": next_cursor}
