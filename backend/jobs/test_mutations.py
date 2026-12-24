from datetime import timedelta

from django.db import connection
from django.test import TransactionTestCase
from django.utils.dateparse import parse_datetime

from .models import Job, JobStatus
from .services import create_job


class JobMutationTests(TransactionTestCase):
    def setUp(self):
        self.job = create_job("same name")
        self.sibling = create_job("same name")
        self.url = f"/api/jobs/{self.job.pk}/"

    def patch(self, status, url=None):
        return self.client.patch(
            url or self.url, {"status_type": status}, content_type="application/json"
        )

    def snapshot(self, job=None):
        jobs = Job.objects.order_by("id")
        events = JobStatus.objects.order_by("id")
        if job is not None:
            jobs = jobs.filter(pk=job.pk)
            events = events.filter(job=job)
        return list(jobs.values()), list(events.values())

    def assert_error(self, response, status):
        self.assertEqual(response.status_code, status)
        data = response.json()
        self.assertEqual(set(data), {"error"})
        self.assertIsInstance(data["error"], str)
        self.assertTrue(data["error"].strip())

    def test_patch_appends_even_repeated_states_and_refreshes_only_the_target(self):
        sibling_before = self.snapshot(self.sibling)
        previous = self.job.updated_at
        history = list(self.job.statuses.order_by("id").values())
        for status in ("FAILED", "COMPLETED", "COMPLETED", "RUNNING", "PENDING"):
            response = self.patch(status)
            self.assertEqual(response.status_code, 200)
            stored = Job.objects.get(pk=self.job.pk)
            self.assertGreater(stored.updated_at, previous)
            previous = stored.updated_at
            data = response.json()
            self.assertEqual(set(data), {"id", "name", "current_status", "created_at", "updated_at"})
            self.assertEqual(data["id"], self.job.id)
            self.assertEqual(data["name"], self.job.name)
            self.assertEqual(data["current_status"], status)
            self.assertEqual(parse_datetime(data["created_at"]), self.job.created_at)
            self.assertEqual(parse_datetime(data["updated_at"]), stored.updated_at)
            rows = list(self.job.statuses.order_by("id").values())
            self.assertEqual(rows[:-1], history)
            self.assertEqual(rows[-1]["status_type"], status)
            history = rows
        self.assertEqual(self.snapshot(self.sibling), sibling_before)

    def test_current_status_orders_by_time_then_id_even_in_patch_response(self):
        future = self.job.created_at + timedelta(days=1)
        self.job.statuses.create(status_type="FAILED", timestamp=future)
        self.job.statuses.create(status_type="COMPLETED", timestamp=future)
        self.job.statuses.create(status_type="RUNNING", timestamp=future - timedelta(hours=1))
        current = Job.objects.with_current_status()
        self.assertEqual(current.get(pk=self.job.pk).current_status, "COMPLETED")
        response = self.patch("FAILED")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["current_status"], "COMPLETED")
        self.assertEqual(self.job.statuses.latest("id").status_type, "FAILED")
        self.assertEqual(current.get(pk=self.sibling.pk).current_status, "PENDING")

    def test_invalid_patch_preserves_parent_and_history(self):
        before = self.snapshot()
        for value in ("", "unknown", "running", " RUNNING", None, True, 1, [], {}):
            with self.subTest(value=value):
                self.assert_error(self.patch(value), 400)
        for body in (
            "", "{", "[]", "null", "{}", '{"name":"x"}',
            '{"status_type":"RUNNING","status_type":"FAILED"}',
            '{"status_type":"FAILED","timestamp":"2026-01-01T00:00:00Z"}',
        ):
            with self.subTest(body=body):
                response = self.client.generic("PATCH", self.url, body, CONTENT_TYPE="application/json")
                self.assert_error(response, 400)
        self.assert_error(self.client.patch(self.url, "bad", content_type="text/plain"), 415)
        self.assert_error(self.client.put(self.url), 405)
        self.assertEqual(self.snapshot(), before)

    def test_parent_update_failure_rolls_back_both_writes(self):
        before = self.snapshot()

        def interrupt(execute, sql, params, many, context):
            result = execute(sql, params, many, context)
            if sql.startswith("UPDATE"):
                self.assertTrue(self.job.statuses.filter(status_type="FAILED").exists())
                raise RuntimeError("interrupted after parent update")
            return result

        with connection.execute_wrapper(interrupt), self.assertRaisesRegex(RuntimeError, "interrupted"):
            self.patch("FAILED")
        self.assertEqual(self.snapshot(), before)

    def test_delete_removes_only_the_target_and_all_its_history(self):
        survivor = self.snapshot(self.sibling)
        self.assertEqual(self.patch("RUNNING").status_code, 200)
        response = self.client.delete(self.url)
        self.assertEqual(response.status_code, 204)
        self.assertEqual(response.content, b"")
        self.assert_error(self.client.delete(self.url), 404)
        self.assert_error(self.patch("FAILED"), 404)
        self.assertEqual(self.snapshot(), survivor)

    def test_missing_and_malformed_ids_return_json_without_writes(self):
        before = self.snapshot()
        for identifier in (self.sibling.pk + 1, 0, -1, "bad", 2**63, "9" * 4301):
            with self.subTest(identifier=identifier):
                url = f"/api/jobs/{identifier}/"
                self.assert_error(self.patch("RUNNING", url), 404)
                self.assert_error(self.client.delete(url), 404)
        self.assertEqual(self.snapshot(), before)
