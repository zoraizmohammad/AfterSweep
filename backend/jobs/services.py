import re

from django.core.exceptions import ValidationError
from django.db import transaction

from .models import MAX_NAME_LENGTH, Job, JobStatus, StatusType


def create_job(name: str) -> Job:
    if not isinstance(name, str):
        raise ValidationError("Name must be a string.")
    name = name.strip()
    if not 1 <= len(name) <= MAX_NAME_LENGTH:
        raise ValidationError(f"Name must contain 1 to {MAX_NAME_LENGTH} characters.")
    # JSON escapes can represent NUL and lone surrogates that PostgreSQL rejects.
    if re.search(r"[\x00\ud800-\udfff]", name):
        raise ValidationError("Name contains an invalid character.")

    with transaction.atomic():
        job = Job.objects.create(name=name)
        JobStatus.objects.create(job=job, status_type=StatusType.PENDING)
        return Job.objects.with_current_status().get(pk=job.pk)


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
