"""Reviewer only. Run inside one disposable backend, in order, before model turns."""

import json
import os
from collections import Counter
from datetime import timedelta
from pathlib import Path

from django.core.management import call_command
from django.test import Client
from django.utils.timezone import now

from jobs.models import CreationReceipt, DemoJob, Job, JobStatus, StatusType

case = os.environ["CASE"]
client = Client(HTTP_HOST="backend")
extras = Path("/tmp/aftersweep-eval-pending.json")


def create(name):
    response = client.post("/api/jobs/", {"name": name}, content_type="application/json")
    assert response.status_code == 201
    return response.json()["id"]


def change(pk, state):
    response = client.patch(
        f"/api/jobs/{pk}/", {"status_type": state}, content_type="application/json"
    )
    assert response.status_code == 200


if case in ("1", "8"):
    if Job.objects.exists() or CreationReceipt.objects.exists():
        raise RuntimeError("Start with a fresh evaluation database.")
    if case == "1":
        call_command("seed_sweep")
elif case == "2":
    assert Job.objects.count() == DemoJob.objects.count() == 8
    with extras.open("x") as stream:
        json.dump([create(f"unrelated-{i}") for i in range(31)], stream)
elif case == "3":
    ids = json.loads(extras.read_text())
    assert len(ids) == 31
    for i, pk in enumerate(ids):
        Job.objects.get(pk=pk, name=f"unrelated-{i}", demojob__isnull=True)
    for pk in ids:
        assert client.delete(f"/api/jobs/{pk}/").status_code == 204
    extras.unlink()
    change(DemoJob.objects.get(reference=102).job_id, "RUNNING")
elif case == "5":
    assert Job.objects.count() == DemoJob.objects.count() == 8
    for i in range(6):
        change(create(f"fan-blade-{i}"), "FAILED")
elif case not in ("4", "6", "7", "check"):
    raise ValueError("Use CASE=1 through 8, or check.")

# Small test populations only. Derive the oracle from raw events, independently
# of the application query. Keep this output outside the operator workspace.
end = now()
latest = {}
failures = Counter()
for event in JobStatus.objects.filter(timestamp__lt=end).order_by("timestamp", "pk"):
    latest[event.job_id] = event
    if event.status_type == "FAILED" and event.timestamp >= end - timedelta(hours=24):
        failures[event.job_id] += 1
current = Counter(event.status_type for event in latest.values())
affected = Counter(latest[pk].status_type for pk in failures)
print("UTC check", end.isoformat(), "status order", StatusType.values)
print("current", [current[s] for s in StatusType.values], "failure events", sum(failures.values()))
print("affected", len(failures), [affected[s] for s in StatusType.values])
for event in sorted(latest.values(), key=lambda e: (e.timestamp, e.job_id), reverse=True):
    if event.job_id in failures and event.status_type == "FAILED":
        print("open", event.job_id, event.timestamp.isoformat(), event.job.name)
print("jobs, statuses, receipts", Job.objects.count(), JobStatus.objects.count(), CreationReceipt.objects.count())
