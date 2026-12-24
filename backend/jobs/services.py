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
    return job
