from datetime import timedelta

from django.db import OperationalError, connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext

from .models import Job, JobStatus
from .test_creation_receipts import snapshot
from .test_seed import SWEEP_TIME, build_sweep_fixture


def url(job_id):
    return f"/api/jobs/{job_id}/history/"


class HistoryTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.ids = build_sweep_fixture()

    def assert_error(self, response, status):
        self.assertEqual(response.status_code, status)
        self.assertEqual(set(response.json()), {"error"})
        self.assertTrue(response.json()["error"].strip())

    def test_read_only_and_invalid_ids(self):
        before = snapshot()
        for method in ("POST", "PUT", "PATCH", "DELETE", "OPTIONS"):
            with self.subTest(method=method):
                response = self.client.generic(method, url(self.ids[102]))
                self.assert_error(response, 405)
                self.assertEqual(response.headers["Allow"], "GET")
        for value in ("abc", "0", "-1", "01", 2**63, "9" * 5000):
            with self.subTest(job_id=str(value)[:20]):
                self.assert_error(self.client.get(url(value)), 404)
        self.assertEqual(snapshot(), before)

    def test_database_failure_does_not_expose_details(self):
        def unavailable(*args):
            raise OperationalError("SELECT password FROM private_data")

        with connection.execute_wrapper(unavailable):
            response = self.client.get(url(self.ids[101]))
        self.assert_error(response, 503)
        self.assertNotRegex(response.json()["error"], r"(?i)select|password|private_data")

    def page(self, pk, **params):
        response = self.client.get(url(pk), params)
        self.assertEqual(response.status_code, 200)
        page = response.json()
        self.assertEqual(set(page), {"job", "results", "next_cursor"})
        return page

    def test_duplicate_names_different_outcomes_and_tied_completion(self):
        before = snapshot()
        for ref, statuses in (
            (101, ["COMPLETED", "RUNNING", "FAILED", "RUNNING", "PENDING"]),
            (102, ["FAILED", "RUNNING", "FAILED", "RUNNING", "PENDING"]),
            (107, ["COMPLETED", "RUNNING", "PENDING"]),
        ):
            job = Job.objects.get(pk=self.ids[ref])
            page = self.page(job.pk)
            self.assertEqual(page["job"], {
                "id": job.pk, "name": job.name, "current_status": statuses[0],
                "created_at": job.created_at.isoformat(), "updated_at": job.updated_at.isoformat(),
            })
            self.assertIsNone(page["next_cursor"])
            rows = page["results"]
            self.assertEqual([event["status_type"] for event in rows], statuses)
            self.assertEqual(rows, [
                {"id": e.pk, "status_type": e.status_type, "timestamp": e.timestamp.isoformat()}
                for e in job.statuses.order_by("-timestamp", "-pk")
            ])
            if ref == 107:
                self.assertEqual(rows[0]["timestamp"], rows[1]["timestamp"])
                self.assertGreater(rows[0]["id"], rows[1]["id"])
        self.assertEqual(snapshot(), before)

    def test_keyset_crosses_large_ties_and_preserves_microseconds(self):
        pk = self.ids[106]
        # Interleave two groups a microsecond apart. Neither insertion order
        # alone nor timestamp alone can produce the expected traversal.
        events = JobStatus.objects.bulk_create([
            JobStatus(job_id=pk, status_type="FAILED", timestamp=SWEEP_TIME + timedelta(microseconds=i % 2))
            for i in range(103)
        ])
        seen = []
        params = {}
        for limit, expected in ((25, 25), (50, 50), (50, 29)):
            with CaptureQueriesContext(connection) as queries:
                page = self.page(pk, **params)
            sql = " ".join(query["sql"].upper() for query in queries)
            self.assertIn(f"LIMIT {limit + 1}", sql)
            self.assertNotIn(" OFFSET ", sql)
            self.assertNotIn("COUNT(", sql)
            self.assertEqual(len(page["results"]), expected)
            self.assertEqual(page["job"]["current_status"], "FAILED")
            seen.extend(row["id"] for row in page["results"])
            params = {"limit": 50, "cursor": page["next_cursor"]}
        self.assertIsNone(page["next_cursor"])
        ordered = sorted(events, key=lambda e: (e.timestamp, e.id), reverse=True)
        pending = JobStatus.objects.get(job_id=pk, status_type="PENDING")
        self.assertEqual(seen, [event.id for event in ordered] + [pending.id])

    def test_cursors_are_signed_and_scoped_to_endpoint_and_job(self):
        pk = self.ids[102]
        cursor = self.page(pk, limit=1)["next_cursor"]
        list_cursor = self.client.get("/api/jobs/", {"limit": 1}).json()["next_cursor"]
        self.assert_error(self.client.get("/api/jobs/", {"cursor": cursor}), 400)
        self.assert_error(self.client.get(url(self.ids[101]), {"cursor": cursor}), 400)
        for value in ("", "broken", cursor[:-2], "x" * 4096, list_cursor, [cursor, cursor]):
            self.assert_error(self.client.get(url(pk), {"cursor": value}), 400)
        for limit in ("0", "-1", "51", "1.2", "1x", "", ["1", "1"]):
            self.assert_error(self.client.get(url(pk), {"limit": limit}), 400)
        for key in ("status", "offset", "job_id"):
            self.assert_error(self.client.get(url(pk), {key: 1}), 400)

    def test_continuation_after_append_and_delete(self):
        pk = self.ids[102]
        first = self.page(pk, limit=1)
        detail = f"/api/jobs/{pk}/"
        response = self.client.patch(detail, {"status_type": "RUNNING"}, content_type="application/json")
        self.assertEqual(response.status_code, 200)
        rest = self.page(pk, cursor=first["next_cursor"])
        full = self.page(pk)
        self.assertEqual(rest["job"], response.json())
        self.assertEqual(full["results"][0]["status_type"], "RUNNING")
        self.assertEqual(full["results"][1:], first["results"] + rest["results"])
        self.assertEqual(self.client.delete(detail).status_code, 204)
        self.assert_error(self.client.get(url(pk), {"cursor": first["next_cursor"]}), 404)
