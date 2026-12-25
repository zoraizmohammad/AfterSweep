"""Optional independent Playwright checks for local output and its public copy."""

import argparse
import csv
import json
import re
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from playwright.sync_api import expect, sync_playwright


def check_files(page, base, root):
    """Compare approved public assets with an unauthenticated download."""
    url = urlsplit(base)
    assert url.scheme == "https" or url.hostname in {"localhost", "127.0.0.1"}
    assert not url.username and not url.password and not url.query and not url.fragment
    manifest = {
        "index.html", "style.css", "demo.js", "mark.svg", "data.json",
        "engineering.css", "engineering.js", "evaluation.css", "evaluation.js", "tools.js", "tools.css", "sandbox.js",
    }
    assert {p.name for p in root.iterdir()} == manifest
    approved = set()
    for path in sorted(root.rglob("*")):
        assert not path.is_symlink()
        if path.is_dir():
            continue
        asset = path.relative_to(root).as_posix()
        assert asset in manifest, asset
        data = path.read_bytes()
        assert not re.search(
            rb"/Users/|/home/|\.codex/|\.git/|BEGIN .*PRIVATE KEY|POSTGRES_PASSWORD|"
            rb"DJANGO_SECRET_KEY|Authorization:|eyJ[a-zA-Z0-9_-]{20,}\.|session_id",
            data, re.I,
        ), asset
        target = urljoin(base, "" if asset == "index.html" else asset)
        response = page.request.get(target, max_redirects=0)
        assert response.status == 200 and response.body() == data, asset
        approved.add(target)
    assert base in approved
    return approved


def check_recording(data, repo):
    """Rebuild counts and example order from event records, independently of the UI."""
    for stage in ("before", "after"):
        snap = data[stage]
        jobs = snap["jobs"]
        assert len({job["id"] for job in jobs}) == len(jobs) == 8
        assert snap["mcp"]["list_jobs"] == {"results": jobs, "next_cursor": None}
        for report in (snap["report"], snap["mcp"]["get_morning_handoff"]):
            start, end = (datetime.fromisoformat(report[k]) for k in ("start", "end"))
            assert start.utcoffset() == end.utcoffset() == timedelta(0)
            assert end - start == timedelta(days=1)
            current, affected, examples, failures = Counter(), Counter(), [], 0
            for job in jobs:
                history = snap["histories"][str(job["id"])]
                events = sorted(history, key=lambda e: (e["timestamp"], e["id"]), reverse=True)
                assert events == history and datetime.fromisoformat(events[0]["timestamp"]) < end
                state = events[0]["status_type"]
                assert state == job["current_status"]
                current[state] += 1
                count = sum(e["status_type"] == "FAILED" and start <= datetime.fromisoformat(e["timestamp"]) < end
                            for e in events)
                if count:
                    affected[state] += 1
                    failures += count
                    if state == "FAILED":
                        examples.append(dict(id=job["id"], name=job["name"], status_timestamp=events[0]["timestamp"]))
            examples.sort(key=lambda e: (e["status_timestamp"], e["id"]), reverse=True)
            assert report["open_examples"] == examples[:5] and report["truncated"] == (len(examples) > 5)
            assert report["failure_events"] == failures == 5 and report["affected_jobs"] == sum(affected.values()) == 4
            for key, counts in (("current", current), ("affected_now", affected)):
                assert report[key] == {s: counts[s] for s in ("PENDING", "RUNNING", "COMPLETED", "FAILED")}

    for name, key, count in (("benchmark", "benchmarks", 72), ("transport", "transport", 21)):
        with (repo / f"dev/{name}-results.csv").open() as stream:
            rows = list(csv.DictReader(stream))
        assert len(rows) == len(data[key]) == count
        for row, recorded in zip(rows, data[key]):
            fields = ({"jobs", "operation", "set", "variant", "db_median_ms", "wall_median_ms", "compact_bytes"}
                      if key == "benchmarks" else
                      {"jobs", "operation", "interface", "bytes_median", "request_median_ms",
                       "sdk_encode_median_ms", "compact_bytes_median"})
            assert recorded.keys() == {field for field in fields if row[field]}
            for field, value in recorded.items():
                assert value == (row[field] if isinstance(value, str) else float(row[field]))


def ids(locator):
    return locator.evaluate_all("rows => rows.map(r => Number(r.dataset.id))")


def counts(page, events, affected, unresolved, total):
    for key, value in zip(("events", "affected", "failed", "total"), (events, affected, unresolved, total)):
        expect(page.locator("#brief-" + key)).to_have_text(str(value))


def check_guide(page, data):
    before = data["before"]
    rows = page.locator("#rows tr")
    assert ids(rows) == [job["id"] for job in before["jobs"]]
    for state in ["PENDING", "COMPLETED", "RUNNING", "FAILED", ""]:
        page.locator(f'.filters input[value="{state}"]').check()
        assert ids(rows) == [job["id"] for job in before["jobs"] if not state or job["current_status"] == state]
        counts(page, 5, 4, 2, 3)
    examples = page.locator("#brief-examples button")
    assert ids(examples) == [j["id"] for j in before["report"]["open_examples"]]
    examples.first.click()
    expect(page.locator("#history-id")).to_have_text(f"#{ids(examples)[0]}")
    page.keyboard.press("Escape")
    start = page.get_by_role("button", name="Start guide")
    start.press("Enter")
    page.locator("#guide-close").click()
    expect(page.locator("#guide")).to_be_hidden()
    start.click()
    twins = page.locator("#twins button")
    assert set(ids(twins)) == {job["id"] for job in before["jobs"] if job["name"] == "wing-mesh-17"}
    for number in ids(twins):
        page.locator(f'#twins button[data-id="{number}"]').click()
        expect(page.locator("#history-id")).to_have_text(f"#{number}")
        expect(page.locator("#history-name")).to_have_text("wing-mesh-17")
        assert ids(page.locator("#history-events li")) == [e["id"] for e in before["histories"][str(number)]]
        page.keyboard.press("Escape")
    page.locator("#guide-run").click()
    counts(page, 5, 4, 1, 2)
    expect(page.locator(f'#rows tr[data-id="{data["changedId"]}"] .status')).to_have_text("Running")
    page.locator("#reset").click()
    counts(page, 5, 4, 2, 3)


def check_edits(page, data):
    rows = page.locator("#rows tr")
    changed = data["changedId"]
    row = page.locator(f'#rows tr[data-id="{changed}"]')
    page.locator('.filters input[value="FAILED"]').check()
    for status, remaining in [("FAILED", 3), ("RUNNING", 2)]:
        row.locator(".change-status").click()
        page.locator("#status-dialog select").select_option(status)
        page.get_by_role("button", name="Apply status").click()
        expect(rows).to_have_count(remaining)
        counts(page, 6, 4, remaining - 1, remaining)
    assert changed not in ids(rows)
    page.locator('.filters input[value=""]').check()
    row.locator(".name").click()
    events = page.locator("#history-events li")
    expect(events).to_have_count(len(data["before"]["histories"][str(changed)]) + 2)
    for i, status in enumerate(["Running", "Failed", "Failed"]):
        expect(events.nth(i)).to_contain_text(status)
    page.keyboard.press("Escape")

    def create(name):
        page.get_by_role("button", name="New job").click()
        field = page.get_by_label("Job name")
        for invalid in ["   ", "🛰" * 121]:
            field.fill(invalid)
            field.press("Enter")
            expect(field).to_be_visible()
        field.fill(name)
        field.press("Enter")
        expect(rows.first).to_contain_text(name)
        expect(rows.first.locator(".status")).to_have_text("Pending")
        return ids(rows)[0]

    # A third matching name must not change the identity of either recorded twin.
    new_id = create("wing-mesh-17")
    assert new_id not in {job["id"] for job in data["before"]["jobs"]}
    row.locator(".name").click()
    page.locator("#compare button").click()
    completed = next(job for job in data["before"]["jobs"]
                     if job["name"] == "wing-mesh-17" and job["id"] != changed)
    expect(page.locator("#history-id")).to_have_text(f"#{completed['id']}")
    expect(page.locator("#history-events li").first).to_contain_text("Completed")
    page.keyboard.press("Escape")
    page.locator("#next").click()
    expect(rows).to_have_count(1)
    page.locator("#previous").click()
    assert ids(rows)[0] == new_id
    rows.first.locator(".delete-job").click()
    page.locator("#delete-dialog").get_by_text("Cancel").click()
    assert ids(rows)[0] == new_id
    rows.first.locator(".delete-job").click()
    page.locator("#delete-dialog").get_by_role("button", name="Delete job").click()
    expect(rows).to_have_count(8)
    assert new_id not in ids(rows)
    label = "<img src=x onerror=alert(1)>"
    create(label + "🛰" * (120 - len(label)))
    expect(rows.first.locator("img")).to_have_count(0)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    counts(page, 6, 4, 1, 2)


def check_explorer(page, data):
    page.locator('a[href="#explorer"]').click()
    capture = data["explorer"]
    schemas = capture["schemas"]
    tools = {"list_jobs": {"cursor", "status", "limit"}, "get_morning_handoff": set(),
             "create_pending_job": {"name", "request_id"}}
    assert set(schemas) == set(tools)
    for tool, fields in tools.items():
        schema = schemas[tool]
        assert set(schema["properties"]) == fields and not schema["additionalProperties"]
        assert set(schema.get("required", [])) == (fields if tool == "create_pending_job" else set())
        page.locator(f'#explorer button[data-tool="{tool}"]').click()
        summary = page.locator("details:has(#schema-json) summary")
        summary.click()
        assert json.loads(page.locator("#schema-json").inner_text()) == schema
        summary.click()
        if tool != "create_pending_job":
            for state in ("before", "after"):
                page.locator("#recording-state").select_option(state)
                assert json.loads(page.locator("#result-json").text_content()) == data[state]["mcp"][tool]
    args = capture["arguments"]
    created = capture["created"]
    assert created["current_status"] == "PENDING" and created["name"] == args["name"]
    assert created["replayed"] is False and capture["replayed"] == dict(created, replayed=True)
    assert "deleted" in capture["lateError"]
    assert json.loads(page.locator("#args-json").text_content()) == args
    assert json.loads(page.locator("#result-json").text_content()) == created
    for i, value in enumerate([args, created, None, args, capture["replayed"], None, capture["lateError"]], 1):
        if i > 1:
            page.locator("#receipt-next").click()
        expect(page.locator("#receipt-step")).to_have_text(f"{i} / 7")
        result = page.locator("#receipt-json")
        if value is None:
            expect(result).to_be_hidden()
        elif isinstance(value, str):
            expect(result).to_have_text(value)
        else:
            assert json.loads(result.inner_text()) == value
    page.locator("#receipt-prev").click()
    expect(page.locator("#receipt-step")).to_have_text("6 / 7")


def check_sections(page, repo, shot):
    page.locator('a[href="#engineering"]').click()
    with (repo / "dev/benchmark-results.csv").open() as stream:
        timings = list(csv.DictReader(stream))
    with (repo / "dev/transport-results.csv").open() as stream:
        wire = list(csv.DictReader(stream))
    for size in ["10000", "100000", "1000000"]:
        page.locator(f'button[data-size="{size}"]').click()
        for group in "ABC":
            page.locator(f'button[data-set="{group}"]').click()
            expected = [f"{float(row['db_median_ms']):.3f} ms" for row in timings
                        if (row["jobs"], row["operation"], row["set"]) == (size, "failed", group)]
            expect(page.locator(".times strong")).to_have_text(expected)
            report = next(row for row in timings if (row["jobs"], row["operation"], row["set"]) ==
                          (size, "handoff", group))
            expect(page.locator("#aggregate")).to_contain_text(f"{float(report['db_median_ms']):.3f} ms")
        for row in wire:
            if row["jobs"] == size and row["operation"] == "handoff":
                expect(page.locator("#wire")).to_contain_text(row["bytes_median"])
                expect(page.locator("#wire")).to_contain_text(f"{float(row['request_median_ms']):.2f} ms")
    expect(page.locator("#aggregate")).to_contain_text("2,000,060")
    shot("performance")
    page.locator('a[href="#evaluation"]').click()
    expect(page.locator(".eval-results li")).to_have_count(8)
    expect(page.locator(".eval-metrics dd")).to_have_text(["10", "8", "1", "0"])
    expect(page.locator('[data-result="Corrected"]')).to_have_count(2)
    expect(page.locator('[data-result="Blocked"]')).to_have_count(1)
    expect(page.locator('[data-result="Retried"]')).to_have_count(1)
    for term in ("timed-out", "explicitly", "unverified", "SDK"):
        expect(page.locator("#evaluation")).to_contain_text(term)
    shot("evaluation")
    page.locator('a[href="#demo"]').click()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url")
    parser.add_argument("--screenshots", type=Path)
    args = parser.parse_args()
    base = args.url.rstrip("/") + "/"
    repo = Path(__file__).resolve().parents[1]
    root = repo / "demo/public"
    data = json.loads((root / "data.json").read_text())
    check_recording(data, repo)
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        for width, height in [(1440, 960), (768, 1024), (390, 844)]:
            context = browser.new_context(viewport=dict(width=width, height=height))
            page = context.new_page()
            page.set_default_timeout(5000)
            approved = check_files(page, base, root)
            errors, requests = [], []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
            page.on("request", lambda r: requests.append((r.method, r.url)))
            page.on("response", lambda r: errors.append(r.url) if not r.ok and r.status != 304 else None)

            def shot(section):
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), section
                if args.screenshots:
                    args.screenshots.mkdir(parents=True, exist_ok=True)
                    page.screenshot(path=args.screenshots / f"{section}-{width}.png", full_page=True)

            page.goto(base)
            counts(page, 5, 4, 2, 3)
            shot("demo")
            check_guide(page, data)
            check_edits(page, data)
            other = browser.new_page()
            other.goto(base)
            counts(other, 5, 4, 2, 3)
            expect(other.locator("#rows tr")).to_have_count(8)
            other.close()
            check_explorer(page, data)
            shot("explorer")
            check_sections(page, repo, shot)
            counts(page, 6, 4, 1, 2)
            page.locator("#reset").click()
            counts(page, 5, 4, 2, 3)
            assert ids(page.locator("#rows tr")) == [job["id"] for job in data["before"]["jobs"]]
            page.locator("#start-guide").click()
            page.locator("#guide-run").click()
            counts(page, 5, 4, 1, 2)
            page.reload()
            counts(page, 5, 4, 2, 3)
            expect(page.locator("#rows tr")).to_have_count(8)
            assert not errors, errors
            assert all(method == "GET" and url in approved for method, url in requests), requests
            print(base, browser.version, width, len(approved), "assets verified", len(requests), "static reads")
            context.close()
        browser.close()


if __name__ == "__main__":
    main()
