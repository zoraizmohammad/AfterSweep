from unittest.mock import patch

from django.db import OperationalError, connection
from django.test import Client, TransactionTestCase

from .test_creation_receipts import KEY, URL, snapshot


class JobDatabaseErrorTests(TransactionTestCase):
    def setUp(self):
        self.client = Client(raise_request_exception=False)

    def assert_unavailable(self, response, *, write=True):
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.headers["Content-Type"], "application/json")
        self.assertEqual(set(response.json()), {"error"})
        message = response.json()["error"]
        self.assertTrue(message.strip())
        self.assertNotRegex(message, r"(?i)SELECT|private_value|password|OperationalError")
        if write:
            self.assertRegex(message, r"(?i)uncertain|unknown|may have|cannot confirm|could not confirm")

    def test_operational_failure_returns_safe_json(self):
        job = self.client.post(URL, {"name": "wing"}, content_type="application/json").json()
        detail = f"{URL}{job['id']}/"
        before = snapshot()

        def unavailable(*args):
            raise OperationalError("SELECT password FROM private_value")

        for method, url, data, headers in (
            ("get", URL, {}, {}),
            ("post", URL, {"name": "next"}, {}),
            ("post", URL, {"name": "next"}, {"Idempotency-Key": KEY}),
            ("patch", detail, {"status_type": "RUNNING"}, {}),
            ("delete", detail, {}, {}),
        ):
            with self.subTest(method=method, keyed=bool(headers)):
                with connection.execute_wrapper(unavailable):
                    response = getattr(self.client, method)(
                        url, data, content_type="application/json", headers=headers
                    )
                self.assert_unavailable(response, write=method != "get")
                self.assertEqual(snapshot(), before)

    def test_lost_commit_acknowledgement_can_leave_a_real_job(self):
        commit = connection.commit

        def lost_ack():
            commit()
            raise OperationalError("private_value")

        def create():
            return self.client.post(
                URL, {"name": "wing"}, content_type="application/json",
                headers={"Idempotency-Key": KEY},
            )

        with patch.object(connection, "commit", lost_ack):
            self.assert_unavailable(create())
        before = snapshot()
        self.assertEqual(list(map(len, before)), [1, 1, 1])
        replay = create()
        self.assertEqual(replay.status_code, 200)
        self.assertIs(replay.json()["replayed"], True)
        self.assertEqual(replay.json()["id"], before[0][0]["id"])
        self.assertEqual(snapshot(), before)
