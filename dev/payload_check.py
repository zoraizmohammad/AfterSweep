"""Measure live payloads. SCALE reads distribution C. The original emoji probe writes."""
import asyncio
import json
import os
from statistics import median
from time import perf_counter_ns
from uuid import uuid4

import httpx

from client import HANDOFF, JOBS, checked_content, connected, rest_page


def summary(samples):
    return dict(min=min(samples), median=median(samples), max=max(samples))


async def sample(scale, operation, request, *, sdk=False):
    # Request wall time includes server work and transport. SDK calls also decode
    # the envelope. Time local re-encoding separately, outside this interval.
    elapsed, encoding, sizes, compact = [], [], [], []
    for trial in range(6):
        start = perf_counter_ns()
        result = await request()
        duration = (perf_counter_ns() - start) / 1e6
        if sdk:
            if result.isError:
                raise RuntimeError(f"{operation} trial {trial} ({duration:.1f} ms): {result.content[0].text}")
            data = checked_content(result)
            start = perf_counter_ns()
            body = result.model_dump_json(by_alias=True, exclude_none=True).encode()
            encode_ms = (perf_counter_ns() - start) / 1e6
        else:
            result.raise_for_status()
            body, data = result.content, result.json()
        if trial:
            elapsed.append(duration)
            sizes.append(len(body))
            if sdk:
                encoding.append(encode_ms)
                compact.append(len(json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()))
    row = dict(scale=scale, operation=operation, interface="SDK" if sdk else "REST",
               request_ms=summary(elapsed), bytes=summary(sizes))
    if sdk:
        row.update(sdk_encode_ms=summary(encoding), compact_bytes=summary(compact))
    print(json.dumps(row))
    return data


async def read_scale(scale):
    async with httpx.AsyncClient(timeout=30, trust_env=False) as http, connected() as (session, _):
        for limit in (25, 50):
            args = {"limit": limit}
            label = f"page{limit}"
            rest = await sample(scale, label, lambda: http.get(JOBS, params=args))
            page = await sample(scale, label, lambda: session.call_tool("list_jobs", args), sdk=True)
            # Django signs each cursor at response time.
            assert page["results"] == rest["results"] and page["next_cursor"] and rest["next_cursor"]
            assert [j["id"] for j in page["results"]] == list(range(scale, scale - limit, -1))
            for job in page["results"]:
                assert job["current_status"] == ("FAILED" if job["id"] % 5 == 0 else "COMPLETED")

        history = await sample(scale, "history", lambda: http.get(f"{JOBS}1/history/"))
        assert history["job"]["id"] == 1 and len(history["results"]) == 25 and history["next_cursor"]
        # The live clock differs from the fixed SQL benchmark cutoff.
        rest = await sample(scale, "handoff", lambda: http.get("http://backend:8000/api/handoff/"))
        report = await sample(scale, "handoff", lambda: session.call_tool(HANDOFF, {}), sdk=True)
        for data in (rest, report):
            assert data["current"] == dict(PENDING=0, RUNNING=0, FAILED=scale // 5, COMPLETED=4 * scale // 5)
            assert data["failure_events"] == data["affected_jobs"] == sum(data["affected_now"].values()) == 0
            assert not data["open_examples"] and not data["truncated"]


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


asyncio.run(read_scale(int(os.environ["SCALE"])) if "SCALE" in os.environ else main())
