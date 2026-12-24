import json
from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db import DataError, IntegrityError, connection
from django.db.models.signals import pre_save
from django.test import TransactionTestCase
from django.utils.dateparse import parse_datetime
from django.utils.timezone import is_aware

from .models import Job, JobStatus
from .services import create_job


class JobCreationTests(TransactionTestCase):
    url = "/api/jobs/"

    def test_post_persists_one_pending_status_per_job_even_for_duplicate_names(self):
        self.assertEqual(connection.vendor, "postgresql")
        seen = set()
        for count, raw in enumerate([" x\t", "x", "  " + "温" * 120 + "\n"], start=1):
            response = self.client.post(self.url, {"name": raw}, content_type="application/json")
            self.assertEqual(response.status_code, 201)
            data = response.json()
            self.assertEqual(set(data), {"id", "name", "created_at", "updated_at", "current_status"})
            job = Job.objects.get(pk=data["id"])
            self.assertNotIn(job.pk, seen)
            seen.add(job.pk)
            self.assertEqual(job.name, raw.strip())
            self.assertEqual(data["name"], job.name)
            self.assertLessEqual(job.created_at, job.updated_at)
            for field in ("created_at", "updated_at"):
                returned = parse_datetime(data[field])
                self.assertTrue(is_aware(returned))
                self.assertLess(abs(returned - getattr(job, field)), timedelta(milliseconds=1))
            event = JobStatus.objects.get(job=job)
            self.assertTrue(is_aware(event.timestamp))
            self.assertEqual(event.status_type, "PENDING")
            self.assertEqual(data["current_status"], event.status_type)
            self.assertEqual(Job.objects.count(), count)
            self.assertEqual(JobStatus.objects.count(), count)

    def test_invalid_requests_never_write(self):
        names = ["", " \t\n", "x" * 121, "a\0b", "\ud800", None, True, 1, [], {}]
        bodies = [json.dumps({"name": name}) for name in names] + [
            "", "{", "{}", "null", "[]", b'{"name":"\xff"}',
            '{"name":"a","name":"b"}', '{"name":"a","extra":true}',
            '{"name":"a","status_type":"RUNNING"}', '{"name":"a","current_status":"PENDING"}',
        ]
        for body in bodies:
            with self.subTest(body=body):
                # Set the header explicitly even when the body is empty.
                response = self.client.generic("POST", self.url, body, CONTENT_TYPE="application/json")
                self.assertEqual(response.status_code, 400)
                self.assertTrue(response.json()["error"])
        wrong_type = self.client.post(self.url, '{"name":"a"}', content_type="text/plain")
        self.assertEqual(wrong_type.status_code, 415)
        self.assertEqual(self.client.get(self.url).status_code, 405)
        self.assertFalse(Job.objects.exists())
        self.assertFalse(JobStatus.objects.exists())

    def test_shared_creation_validates_names_without_http(self):
        for value in (None, "\t ", "x" * 121, "a\0b"):
            with self.subTest(value=value), self.assertRaises(ValidationError):
                create_job(value)
        self.assertFalse(Job.objects.exists())
        self.assertFalse(JobStatus.objects.exists())

    def test_status_insert_failure_rolls_back_the_already_inserted_job(self):
        def interrupt(sender, instance, **kwargs):
            self.assertEqual(Job.objects.get(pk=instance.job_id).name, "interrupted")
            self.assertFalse(JobStatus.objects.exists())
            raise RuntimeError("injected failure before status insert")

        pre_save.connect(interrupt, sender=JobStatus)
        try:
            with self.assertRaisesRegex(RuntimeError, "injected failure"):
                create_job("interrupted")
        finally:
            pre_save.disconnect(interrupt, sender=JobStatus)
        self.assertFalse(Job.objects.exists())
        self.assertFalse(JobStatus.objects.exists())
        retry = create_job(" retry ")
        self.assertEqual(retry.name, "retry")
        self.assertEqual(JobStatus.objects.get(job=retry).status_type, "PENDING")

    def test_postgres_constraints_and_history_cascade(self):
        with self.assertRaises(IntegrityError):
            Job.objects.create(name="  ")
        with self.assertRaises(DataError):
            Job.objects.create(name="x" * 121)
        job = create_job("history")
        for status in ("RUNNING", "COMPLETED", "FAILED"):
            JobStatus.objects.create(job=job, status_type=status)
        self.assertEqual(JobStatus.objects.filter(job=job).count(), 4)
        with self.assertRaises(IntegrityError):
            JobStatus.objects.create(job=job, status_type="OTHER")
        with self.assertRaises(IntegrityError):
            JobStatus.objects.create(job_id=-1, status_type="PENDING")
        job.delete()
        self.assertFalse(JobStatus.objects.exists())

    def test_latest_status_index_exists_in_postgres(self):
        with connection.cursor() as cursor:
            constraints = connection.introspection.get_constraints(cursor, JobStatus._meta.db_table)
        indexes = [(c["columns"], c["orders"]) for c in constraints.values() if c["index"]]
        self.assertIn((["job_id", "timestamp", "id"], ["ASC", "DESC", "DESC"]), indexes)
