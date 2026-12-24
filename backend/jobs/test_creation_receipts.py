from concurrent.futures import Future, ThreadPoolExecutor
from time import monotonic
from uuid import UUID

from django.db import IntegrityError, connection, connections, transaction
from django.db.models.signals import post_save
from django.test import Client, TransactionTestCase

from .models import CreationReceipt, Job, JobStatus


KEY = "1b47ee29-9e39-4ae5-82d4-3e4e4e04b157"
OTHER = "b2e08831-e41e-4a1c-9d4e-5d09f1664a3b"
URL = "/api/jobs/"


def post(name="mesh", key=KEY):
    headers = {} if key is None else {"Idempotency-Key": key}
    return Client().post(URL, {"name": name}, content_type="application/json", headers=headers)


def snapshot():
    return [list(model.objects.order_by("pk").values()) for model in (Job, JobStatus, CreationReceipt)]


class CreationReceiptTests(TransactionTestCase):
    def assert_error(self, response, status):
        self.assertEqual(response.status_code, status)
        self.assertEqual(set(response.json()), {"error"})
        self.assertTrue(response.json()["error"].strip())

    def assert_created(self, response, key=KEY):
        self.assertEqual(response.status_code, 201)
        data = response.json()
        job = Job.objects.get(pk=data["id"])
        expected = {
            "id": job.pk, "name": "mesh", "current_status": "PENDING",
            "created_at": job.created_at.isoformat(), "updated_at": job.updated_at.isoformat(),
        }
        self.assertEqual(job.name, "mesh")
        self.assertEqual(JobStatus.objects.get(job=job).status_type, "PENDING")
        if key is not None:
            self.assertEqual(CreationReceipt.objects.values().get(job=job), {
                "key": UUID(key), "job_id": job.pk,
            })
            expected["replayed"] = False
            self.assertIs(data["replayed"], False)
        self.assertEqual(data, expected)
        return data

    def test_only_keyed_requests_store_receipts_and_distinct_keys_allow_duplicates(self):
        jobs = [self.assert_created(post(key=None), None) for _ in range(2)]
        self.assertFalse(CreationReceipt.objects.exists())
        jobs.extend(self.assert_created(post(key=key), key) for key in (KEY, OTHER))
        self.assertEqual(len({job["id"] for job in jobs}), 4)
        self.assertEqual(list(map(len, snapshot())), [4, 4, 2])
        self.assertEqual(connection.vendor, "postgresql")
        with connection.cursor() as cursor:
            table = CreationReceipt._meta.db_table
            columns = connection.introspection.get_table_description(cursor, table)
            constraints = connection.introspection.get_constraints(cursor, table)
        fields = {col.name: col for col in columns}
        self.assertEqual(set(fields), {"key", "job_id"})
        key = fields["key"]
        self.assertEqual(connection.introspection.get_field_type(key.type_code, key), "UUIDField")
        self.assertIn(["key"], [c["columns"] for c in constraints.values() if c["primary_key"]])
        self.assertTrue(fields["job_id"].null_ok)
        links = [c["foreign_key"] for c in constraints.values() if c["columns"] == ["job_id"]]
        self.assertIn((Job._meta.db_table, "id"), links)
        with self.assertRaises(IntegrityError):
            CreationReceipt.objects.create(key=UUID(int=1), job_id=jobs[-1]["id"])

    def test_replay_returns_the_current_job_without_writes(self):
        first = self.assert_created(post(" \tmesh\n"))
        before = snapshot()
        replay = post()
        self.assertEqual(replay.status_code, 200)
        self.assertEqual(replay.json(), first | {"replayed": True})
        self.assertIs(replay.json()["replayed"], True)
        self.assert_error(post("Mesh"), 409)
        self.assertEqual(snapshot(), before)

        url = f"{URL}{first['id']}/"
        for state in ("RUNNING", "COMPLETED"):
            changed = self.client.patch(url, {"status_type": state}, content_type="application/json")
            self.assertEqual(changed.status_code, 200)
            self.assertEqual(changed.json()["current_status"], state)
            before = snapshot()
            replay = post(" mesh ")
            self.assertEqual(replay.status_code, 200)
            self.assertEqual(replay.json(), changed.json() | {"replayed": True})
            self.assertEqual(snapshot(), before)

    def test_deleted_job_leaves_a_tombstone(self):
        job = self.assert_created(post())
        self.assertEqual(self.client.delete(f"{URL}{job['id']}/").status_code, 204)
        for name in ("mesh", "different"):
            self.assert_error(post(name), 410)
        self.assertEqual(snapshot(), [[], [], [{"key": UUID(KEY), "job_id": None}]])

    def test_invalid_requests_do_not_consume_a_key(self):
        for key in ("", " ", "invalid", KEY.upper(), KEY.replace("-", ""), "{" + KEY + "}",
                    "urn:uuid:" + KEY, " " + KEY, KEY + " ", KEY + "," + OTHER):
            with self.subTest(key=key):
                self.assert_error(post(key=key), 400)
        for name in (None, False, 1, [], "", " \t", "a\0b", "x" * 121):
            with self.subTest(name=name):
                self.assert_error(post(name), 400)
        for body in (
            "", "{", "{}", "[]", '{"name":"a","name":"b"}', '[{"name":"mesh"},{"name":"next"}]',
            '{"name":"mesh","status_type":"RUNNING"}', '{"name":"mesh","key":1}',
            '{"name":"mesh","command":"run"}', '{"name":"mesh","id":1}',
            '{"name":"mesh","batch":[{"name":"next"}]}',
        ):
            with self.subTest(body=body):
                response = self.client.generic(
                    "POST", URL, body, CONTENT_TYPE="application/json", HTTP_IDEMPOTENCY_KEY=KEY
                )
                self.assert_error(response, 400)
        self.assertEqual(snapshot(), [[], [], []])
        self.assert_created(post())

    def test_failure_after_pending_insert_rolls_back_and_allows_retry(self):
        def interrupt(sender, instance, **kwargs):
            self.assertTrue(connection.in_atomic_block)
            self.assertEqual(CreationReceipt.objects.get().pk, UUID(KEY))
            self.assertEqual(JobStatus.objects.get().job_id, Job.objects.get().pk)
            self.assertEqual(instance.status_type, "PENDING")
            raise RuntimeError("interrupted after pending insert")

        post_save.connect(interrupt, sender=JobStatus)
        try:
            with self.assertRaisesRegex(RuntimeError, "interrupted after pending insert"):
                post()
        finally:
            post_save.disconnect(interrupt, sender=JobStatus)
        self.assertEqual(snapshot(), [[], [], []])
        self.assert_created(post())

    def race(self, name):
        second_pid = Future()

        def compete():
            try:
                with connection.cursor() as cursor:
                    cursor.execute("SET statement_timeout = '10s'")
                    cursor.execute("SELECT pg_backend_pid()")
                    second_pid.set_result(cursor.fetchone()[0])
                return post(name)
            finally:
                connections.close_all()

        # Hold the winning transaction until PostgreSQL confirms a real lock wait.
        with ThreadPoolExecutor(max_workers=1) as pool:
            with transaction.atomic(), connection.cursor() as cursor:
                first = self.assert_created(post())
                contender = pool.submit(compete)
                pid = second_pid.result(timeout=5)
                deadline = monotonic() + 5
                while True:
                    cursor.execute("SELECT pg_backend_pid(), pg_blocking_pids(%s)", [pid])
                    winner, blockers = cursor.fetchone()
                    self.assertNotEqual(winner, pid)
                    if winner in blockers:
                        break
                    if contender.done() or monotonic() >= deadline:
                        self.fail("The second connection never waited for the first transaction")
            second = contender.result(timeout=10)
        self.assertEqual(list(map(len, snapshot())), [1, 1, 1])
        return first, second

    def test_concurrent_replay(self):
        first, second = self.race(" mesh ")
        self.assertEqual(second.status_code, 200)
        self.assertEqual(second.json(), first | {"replayed": True})

    def test_concurrent_conflict(self):
        _, second = self.race("other")
        self.assert_error(second, 409)
