"""Capture REST responses and matching MCP results in the disposable MCP container."""

import asyncio
import csv
import json
import sys
from contextlib import redirect_stdout

import httpx

import recorded


def measurements(name, labels, metrics):
    """Publish only approved dimensions and numeric measurements from the local runs."""
    rows = []
    with open(f"/tmp/{name}-results.csv", newline="") as source:
        for row in csv.DictReader(source):
            values = {key: row[key] for key in labels}
            values["jobs"] = int(row["jobs"])
            for key in metrics:
                if row[key]:
                    value = json.loads(row[key])
                    assert type(value) in (int, float) and value > 0
                    if key.replace("_median", "_min") in row and "_median" in key:
                        assert float(row[key.replace("_median", "_min")]) <= value <= float(
                            row[key.replace("_median", "_max")])
                    values[key] = value
            rows.append(values)
    return rows


def benchmarks():
    rows = measurements("benchmark", ("set", "operation", "variant"),
                        ("db_median_ms", "wall_median_ms", "compact_bytes"))
    expected = {(op, "baseline") for op in ("page25", "page50", "deep50", "history", "handoff", "failed")}
    expected.update({("failed", "index"), ("failed", "candidate")})
    assert len(rows) == 72
    for size in (10000, 100000, 1000000):
        for group in "ABC":
            assert {(r["operation"], r["variant"]) for r in rows
                    if r["set"] == group and r["jobs"] == size} == expected
    return rows


def transport():
    rows = measurements("transport", ("operation", "interface"),
                        ("request_median_ms", "bytes_median", "compact_bytes_median", "sdk_encode_median_ms"))
    expected = {(op, iface) for op in ("page25", "page50", "handoff") for iface in ("REST", "SDK")}
    expected.add(("history", "REST"))
    assert len(rows) == 21
    for size in (10000, 100000, 1000000):
        assert {(r["operation"], r["interface"]) for r in rows if r["jobs"] == size} == expected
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
    with redirect_stdout(sys.stderr):
        explorer = await recorded.explorer()
    print(json.dumps(dict(before=before, after=after, changedId=pk, explorer=explorer,
                          benchmarks=benchmarks(), transport=transport()),
                     ensure_ascii=False, indent=2))


asyncio.run(main(int(sys.argv[1])))
