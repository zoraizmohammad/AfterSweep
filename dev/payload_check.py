"""Measure the SDK result (excluding JSON-RPC and HTTP) in an empty disposable project."""
import asyncio
import json
from uuid import uuid4

import httpx

from client import JOBS, checked_content, connected, rest_page


def measure(tool, result):
    data = checked_content(result)
    wire = result.model_dump_json(by_alias=True, exclude_none=True).encode("utf-8")
    compact = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    print(f"{tool}: {len(wire)} bytes for SDK CallToolResult, {len(compact)} for compact structuredContent")
    return data


async def main():
    label = "🚀" * 120
    async with asyncio.timeout(60), httpx.AsyncClient(timeout=5, trust_env=False) as http, connected() as (session, _):
        if (await rest_page(http))["results"]:
            raise RuntimeError("Expected an empty disposable database")
        result = await session.call_tool("create_pending_job", {"name": label, "request_id": str(uuid4())})
        created = measure("create_pending_job", result)
        assert created["name"] == label and not created["replayed"] and created["current_status"] == "PENDING"
        ids = [created["id"]]
        for _ in range(50):
            response = await http.post(JOBS, json={"name": label})
            assert response.status_code == 201
            ids.append(response.json()["id"])
        assert len(set(ids)) == 51
        for pk in ids:
            response = await http.patch(f"{JOBS}{pk}/", json={"status_type": "FAILED"})
            assert response.status_code == 200
        for limit in (25, 50):
            args = {"status": "FAILED", "limit": limit}
            page = measure(f"list_jobs({limit})", await session.call_tool("list_jobs", args))
            assert len(page["results"]) == limit and page["next_cursor"]
            assert all(job["name"] == label for job in page["results"])
            assert page["results"] == (await rest_page(http, **args))["results"]
        report = measure("get_morning_handoff", await session.call_tool("get_morning_handoff", {}))
        assert report["failure_events"] == report["affected_jobs"] == report["affected_now"]["FAILED"] == 51
        assert report["current"]["FAILED"] == 51 and report["truncated"]
        assert [row["id"] for row in report["open_examples"]] == ids[-5:][::-1]
        assert all(job["name"] == label for job in report["open_examples"])
        print("Verified 51 identically named jobs, 51 failures, latest 5 unresolved IDs and truncation")


asyncio.run(main())
