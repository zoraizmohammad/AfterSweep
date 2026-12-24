from datetime import timedelta

from django.db import connection
from django.test import TestCase
from django.utils import timezone

from .models import Job, JobStatus
from .services import create_job


class JobPaginationTests(TestCase):
    url = "/api/jobs/"

    def make_jobs(self, count):
        jobs = Job.objects.bulk_create([Job(name="duplicate") for _ in range(count)])
        # Three interleaved groups force ties and sub-millisecond cursor boundaries.
        start = timezone.now().replace(microsecond=123000) - timedelta(days=1)
        for i, job in enumerate(jobs):
            job.created_at = start + timedelta(microseconds=i % 3)
        Job.objects.bulk_update(jobs, ["created_at"])
        JobStatus.objects.bulk_create([
            JobStatus(job=job, status_type="PENDING") for job in jobs
        ])
        return sorted(jobs, key=lambda job: (job.created_at, job.id), reverse=True)

    def page(self, **params):
        response = self.client.get(self.url, params)
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(set(data), {"results", "next_cursor"})
        for row in data["results"]:
            self.assertEqual(set(row), {"id", "name", "created_at", "updated_at", "current_status"})
        return data

    def assert_bad_request(self, **params):
        with self.assertNumQueries(0):
            response = self.client.get(self.url, params)
        self.assertEqual(response.status_code, 400)
        self.assertTrue(response.json()["error"])

    def test_empty_results_and_default_limit(self):
        empty = {"results": [], "next_cursor": None}
        self.assertEqual(self.page(), empty)
        jobs = self.make_jobs(26)
        self.assertEqual(self.page(status="FAILED"), empty)
        first = self.page()
        self.assertEqual([row["id"] for row in first["results"]], [job.id for job in jobs[:25]])
        self.assertTrue(first["next_cursor"])

    def test_static_traversal_splits_every_creation_time_tie_without_gaps(self):
        jobs = self.make_jobs(12)
        page = self.page(limit=3)
        seen = []
        for number in range(4):
            if number:
                self.assertIsInstance(page["next_cursor"], str)
                page = self.page(limit=3, cursor=page["next_cursor"])
            self.assertEqual(len(page["results"]), 3)
            seen.extend(row["id"] for row in page["results"])
        self.assertEqual(len(set(seen)), len(jobs))
        self.assertEqual(seen, [job.id for job in jobs])
        self.assertIsNone(page["next_cursor"])

    def test_newer_insert_does_not_shift_the_next_page(self):
        jobs = self.make_jobs(4)
        first = self.page(limit=2)
        create_job("newer")
        last = self.page(limit=2, cursor=first["next_cursor"])
        self.assertEqual([row["id"] for row in last["results"]], [job.id for job in jobs[2:]])
        self.assertIsNone(last["next_cursor"])

    def test_latest_status_filter_precedes_limit_and_follows_cursor(self):
        jobs = self.make_jobs(10)
        stamp = timezone.now()
        failed = [jobs[i] for i in (2, 5, 8)]
        for job in [jobs[0], *failed]:
            job.statuses.create(status_type="FAILED", timestamp=stamp)
        jobs[0].statuses.create(status_type="COMPLETED", timestamp=stamp)
        jobs[0].statuses.create(status_type="FAILED", timestamp=stamp - timedelta(hours=1))
        first = self.page(limit=2, status="FAILED")
        self.assertEqual(len(first["results"]), 2)
        cursor = first["next_cursor"]
        self.assertTrue(cursor)
        last = self.page(limit=2, cursor=cursor)
        self.assertEqual(last, self.page(limit=2, cursor=cursor, status="FAILED"))
        self.assertIsNone(last["next_cursor"])
        rows = first["results"] + last["results"]
        self.assertEqual([row["id"] for row in rows], [job.id for job in failed])
        self.assertTrue(all(row["current_status"] == "FAILED" for row in rows))
        self.assertEqual(self.page()["results"][0]["current_status"], "COMPLETED")
        self.assert_bad_request(cursor=cursor, status="COMPLETED")
        self.assert_bad_request(cursor=self.page(limit=1)["next_cursor"], status="FAILED")

    def test_malformed_and_duplicate_parameters(self):
        self.make_jobs(2)
        cursor = self.page(limit=1)["next_cursor"]
        for limit in ("", "0", "-1", "51", "2.5", "x", "9" * 4301, ["1", "2"]):
            with self.subTest(limit=limit):
                self.assert_bad_request(limit=limit)
        tampered = ("B" if cursor.startswith("A") else "A") + cursor[1:]
        for value in ("", "!!!", "e30", "é", tampered, cursor[:-3], "A" * 4096, [cursor, cursor]):
            with self.subTest(cursor=value):
                self.assert_bad_request(cursor=value)
        for status in ("", "unknown", "failed", ["PENDING", "FAILED"]):
            with self.subTest(status=status):
                self.assert_bad_request(status=status)
        self.assert_bad_request(offset=1)
        self.assert_bad_request(x=[""] * 1001)

    def test_small_full_and_continuation_pages_use_one_bounded_query_each(self):
        self.make_jobs(51)

        def measured_page(limit, **params):
            with self.assertNumQueries(1) as queries:
                page = self.page(limit=limit, **params)
            sql = queries[0]["sql"].upper()
            self.assertNotIn(" OFFSET ", sql)
            self.assertNotIn("COUNT(", sql)
            self.assertIn(f"LIMIT {limit + 1}", sql)
            self.assertEqual(len(page["results"]), limit)
            return page

        small = measured_page(1)
        measured_page(50)
        measured_page(50, status="PENDING")
        self.assertIsNone(measured_page(50, cursor=small["next_cursor"])["next_cursor"])

    def test_creation_order_index_exists_in_postgres(self):
        with connection.cursor() as cursor:
            constraints = connection.introspection.get_constraints(cursor, Job._meta.db_table)
        indexes = [(c["columns"], c["orders"]) for c in constraints.values() if c["index"]]
        self.assertIn((["created_at", "id"], ["DESC", "DESC"]), indexes)
