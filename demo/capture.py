"""Capture REST responses and matching MCP results in the disposable MCP container."""

import asyncio
import csv
import json
import sys
from contextlib import redirect_stdout

import httpx

import recorded


def benchmarks():
    rows = []
    with open("/tmp/benchmark-results.csv", newline="") as source:
        for row in csv.DictReader(source):
            if row["jobs"] != "1000000" or row["operation"] not in ("failed", "handoff"):
                continue
            del row["final_plan_rows_per_loop_x_loops"]
            values = {k: v if k in ("set", "operation", "variant") else json.loads(v)
                      for k, v in row.items()}
            assert values["SQL"] == 1
            for layer in ("db", "wall"):
                low, mid, high = (values[f"{layer}_{s}_ms"] for s in ("min", "median", "max"))
                assert 0 < low <= mid <= high
            rows.append(values)
    expected = {("failed", v) for v in ("baseline", "index", "candidate")} | {("handoff", "baseline")}
    assert len(rows) == 12
    for group in "ABC":
        assert {(r["operation"], r["variant"]) for r in rows if r["set"] == group} == expected
    return rows


async def snapshot(http):
    page = (await http.get("jobs/")).raise_for_status().json()
    jobs = page["results"]
    assert len(jobs) == 8 and page["next_cursor"] is None
    histories = {}
    for job in jobs:
        pk = job["id"]
        history = (await http.get(f"jobs/{pk}/history/")).raise_for_status().json()
        assert history["job"] == job and history["next_cursor"] is None
        histories[pk] = history["results"]

    report = (await http.get("handoff/")).raise_for_status().json()
    with redirect_stdout(sys.stderr):
        mcp = await recorded.capture()
    assert mcp["list_jobs"] == page
    # Each interface chooses its own UTC cutoff. Preserve both windows verbatim.
    def facts(data):
        return {k: v for k, v in data.items() if k not in ("start", "end")}

    assert facts(report) == facts(mcp["get_morning_handoff"])
    return dict(jobs=jobs, histories=histories, report=report, mcp=mcp)


async def main(pk):
    async with httpx.AsyncClient(base_url="http://backend:8000/api/", trust_env=False) as http:
        before = await snapshot(http)
        old = before["histories"][pk]
        assert old[0]["status_type"] == "FAILED"
        response = await http.patch(f"jobs/{pk}/", json={"status_type": "RUNNING"})
        response.raise_for_status()
        after = await snapshot(http)
    new = after["histories"][pk]
    assert new[0]["status_type"] == "RUNNING" and new[1:] == old
    for job_id, events in before["histories"].items():
        if job_id != pk:
            assert after["histories"][job_id] == events
    for state, recent, total in ((before, 2, 3), (after, 1, 2)):
        report = state["report"]
        assert report["failure_events"] == 5 and report["affected_jobs"] == 4
        assert report["affected_now"]["FAILED"] == recent and report["current"]["FAILED"] == total
    print(json.dumps(dict(before=before, after=after, benchmarks=benchmarks(), changedId=pk),
                     ensure_ascii=False, indent=2))


asyncio.run(main(int(sys.argv[1])))
