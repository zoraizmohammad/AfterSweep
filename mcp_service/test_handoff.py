"""Challenge the MCP report handler with controlled upstream HTTP responses."""

from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

import httpx
from mcp.server.fastmcp.exceptions import ToolError

from server import server


START = "2026-05-31T12:00:00Z"
END = "2026-06-01T12:00:00Z"
ZERO = dict(PENDING=0, RUNNING=0, COMPLETED=0, FAILED=0)


def report(failed=0):
    return {
        "start": START,
        "end": END,
        "current": dict(ZERO, FAILED=failed),
        "affected_now": dict(ZERO, FAILED=failed),
        "failure_events": failed,
        "affected_jobs": failed,
        "open_examples": [
            {"id": i, "name": "private_label", "status_timestamp": START}
            for i in range(5, 5 - min(5, failed), -1)
        ],
        "truncated": failed > 5,
    }


class UpstreamReportTests(IsolatedAsyncioTestCase):
    async def call(self, response):
        with patch.object(httpx.AsyncClient, "get", return_value=response) as get:
            try:
                return await server.call_tool("get_morning_handoff", {})
            finally:
                get.assert_awaited_once_with("http://backend:8000/api/handoff/")

    async def assert_rejected(self, response):
        with self.assertRaises(ToolError) as error:
            await self.call(response)
        self.assertRegex(str(error.exception), "(?i)report|handoff")
        self.assertNotIn("private_label", str(error.exception))

    async def test_valid_empty_recovered_boundary_and_truncated(self):
        recovered = dict(
            report(), failure_events=7, affected_jobs=3,
            affected_now=dict(ZERO, RUNNING=1, COMPLETED=1, PENDING=1),
            current=dict(ZERO, RUNNING=1, COMPLETED=1, PENDING=2, FAILED=4),
        )
        for data in (report(), dict(report(), current=dict(ZERO, FAILED=2)),
                     recovered, report(1), report(5), report(6)):
            with self.subTest(data=data):
                self.assertEqual(await self.call(httpx.Response(200, json=data)), data)

    async def test_inconsistent_totals_or_window(self):
        for label, data in {
            "short": dict(report(), end="2026-06-01T11:59:59.999999Z"),
            "long": dict(report(), end="2026-06-01T12:00:00.000001Z"),
            "reversed": dict(report(), start=END, end=START),
            "affected sum": dict(report(1), affected_jobs=2, failure_events=2,
                                 current=dict(ZERO, FAILED=2)),
            "events without jobs": dict(report(), failure_events=1),
            "too few events": dict(report(2), failure_events=1),
            "affected exceeds current in one state": dict(report(1), current=dict(ZERO, RUNNING=2)),
        }.items():
            with self.subTest(case=label):
                await self.assert_rejected(httpx.Response(200, json=data))

    async def test_inconsistent_examples(self):
        first, second = report(2)["open_examples"]
        for label, data in {
            "repeated ID": dict(report(2), open_examples=[first, first]),
            "before start": dict(report(1), open_examples=[
                dict(first, status_timestamp="2026-05-31T11:59:59.999999Z")]),
            "at end": dict(report(1), open_examples=[dict(first, status_timestamp=END)]),
            "missing": dict(report(1), open_examples=[]),
            "extra": dict(report(1), open_examples=[first, second]),
            "too few while truncated": dict(report(6), open_examples=[first]),
            "false truncation": dict(report(5), truncated=True),
            "hidden truncation": dict(report(6), truncated=False),
        }.items():
            with self.subTest(case=label):
                await self.assert_rejected(httpx.Response(200, json=data))

    async def test_malformed_responses(self):
        for response in (
            httpx.Response(503, text="private_label"),
            httpx.Response(200, text="private_label"),
            httpx.Response(200, content=b"{private_label", headers={"Content-Type": "application/json"}),
            httpx.Response(200, json={"private_label": 1}),
            httpx.Response(200, json=dict(report(), failure_events=False)),
            httpx.Response(200, json=dict(report(), start=START[:-1])),
        ):
            with self.subTest(response=response):
                await self.assert_rejected(response)
