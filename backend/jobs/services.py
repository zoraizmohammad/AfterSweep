import re

from django.core.exceptions import ValidationError
from django.db import transaction

from .models import MAX_NAME_LENGTH, CreationReceipt, Job, JobStatus, StatusType


class IdempotencyConflict(Exception):
    """The key belongs to a job with another name."""


class CreatedJobDeleted(Exception):
    """The job was deleted and its creation key remains reserved."""


def create_job(name: str) -> Job:
    job, _ = create_or_replay_job(name)
    return job


def _replay_job(receipt: CreationReceipt, name: str) -> Job:
    # DELETE locks the job before clearing its receipt. Never lock the receipt first.
    job = Job.objects.select_for_update().filter(pk=receipt.job_id).first()
    if job is None:
        raise CreatedJobDeleted
    if job.name != name:
        raise IdempotencyConflict
    # Use a fresh snapshot in case a status update committed while we waited.
    return Job.objects.with_current_status().get(pk=job.pk)


def create_or_replay_job(name: str, key: str | None = None) -> tuple[Job, bool]:
    if not isinstance(name, str):
        raise ValidationError("Name must be a string.")
    name = name.strip()
    if not 1 <= len(name) <= MAX_NAME_LENGTH:
        raise ValidationError(f"Name must contain 1 to {MAX_NAME_LENGTH} characters.")
    # JSON escapes can represent NUL and lone surrogates that PostgreSQL rejects.
    if re.search(r"[\x00\ud800-\udfff]", name):
        raise ValidationError("Name contains an invalid character.")
    if key is not None and (
        not isinstance(key, str)
        or not re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", key)
    ):
        raise ValidationError("Idempotency-Key must be a lowercase hyphenated UUID.")

    with transaction.atomic():
        receipt = None
        if key is not None:
            # The unique key arbitrates concurrent attempts before either inserts a job.
            receipt, claimed = CreationReceipt.objects.get_or_create(key=key)
            if not claimed:
                return _replay_job(receipt, name), True

        job = Job.objects.create(name=name)
        JobStatus.objects.create(job=job, status_type=StatusType.PENDING)
        if receipt is not None:
            receipt.job = job
            receipt.save(update_fields=["job"])
        return Job.objects.with_current_status().get(pk=job.pk), False


def append_status(job_id: int, status_type: str) -> Job:
    if not isinstance(status_type, str) or status_type not in StatusType.values:
        raise ValidationError(
            f"Expected status_type to be one of {', '.join(StatusType.values)}."
        )

    with transaction.atomic():
        job = Job.objects.select_for_update().get(pk=job_id)
        # The timestamp default runs after the lock, even if another writer held it.
        JobStatus.objects.create(job=job, status_type=status_type)
        job.save(update_fields=["updated_at"])
        return Job.objects.with_current_status().get(pk=job.pk)


def delete_job(job_id: int) -> None:
    with transaction.atomic():
        job = Job.objects.select_for_update().get(pk=job_id)
        job.delete()
