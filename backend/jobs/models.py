from django.db import models
from django.utils import timezone

MAX_NAME_LENGTH = 120


class JobQuerySet(models.QuerySet):
    def with_current_status(self):
        latest = JobStatus.objects.filter(job_id=models.OuterRef("pk")).order_by(
            "-timestamp", "-id"
        )
        return self.annotate(
            current_status=models.Subquery(latest.values("status_type")[:1])
        )


class Job(models.Model):
    objects = JobQuerySet.as_manager()

    name = models.CharField(max_length=MAX_NAME_LENGTH)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [models.Index(fields=["-created_at", "-id"], name="job_created_id_desc")]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(name__regex=r"\S"), name="job_name_nonblank"
            )
        ]


class DemoJob(models.Model):
    reference = models.PositiveSmallIntegerField(primary_key=True)
    job = models.OneToOneField(Job, on_delete=models.CASCADE)


class CreationReceipt(models.Model):
    key = models.UUIDField(primary_key=True)
    job = models.OneToOneField(Job, null=True, on_delete=models.SET_NULL)


class StatusType(models.TextChoices):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class JobStatus(models.Model):
    # The history index starts with job_id, so a separate FK index is redundant.
    job = models.ForeignKey(
        Job, on_delete=models.CASCADE, related_name="statuses", db_index=False
    )
    status_type = models.CharField(max_length=9, choices=StatusType)
    timestamp = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(status_type__in=StatusType.values),
                name="job_status_type_valid",
            )
        ]
        indexes = [
            models.Index(fields=["job", "-timestamp", "-id"], name="job_status_latest")
        ]
