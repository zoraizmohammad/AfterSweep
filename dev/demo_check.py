"""Optional independent Playwright checks for local output and its public copy."""

import argparse
import csv
import json
import re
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
        "engineering.css", "engineering.js", "evaluation.css", "evaluation.js", "tools.js",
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


def ids(locator):
    return locator.evaluate_all("rows => rows.map(r => Number(r.dataset.id))")


def check_demo(page, data):
    rows = page.locator("#rows tr")
    expect(rows).to_have_count(8)
    for stage, unresolved, total in [("before", 2, 3), ("after", 1, 2)]:
        page.locator(f'[data-snapshot="{stage}"]').click()
        snap = data[stage]
        jobs = snap["jobs"]
        if stage == "after":
            assert data["changedId"] not in ids(rows)
            assert len(ids(rows)) == 2
        for state in ["PENDING", "COMPLETED", "RUNNING", "", "FAILED"]:
            page.locator(f'.filters input[value="{state}"]').check()
            assert ids(rows) == [j["id"] for j in jobs if not state or j["current_status"] == state]
            if not state:
                changed = [data["changedId"]] if stage == "after" else []
                assert ids(page.locator("#rows .changed")) == changed
        for key, count in zip(("events", "affected", "failed", "total"), (5, 4, unresolved, total)):
            expect(page.locator("#brief-" + key)).to_have_text(str(count))
        examples = page.locator("#brief-examples button")
        assert ids(examples) == [j["id"] for j in snap["report"]["open_examples"]]
        examples.first.click()
        expect(page.locator("#history-id")).to_have_text(f"#{ids(examples)[0]}")
        page.locator("#history .close").click()
        twins = page.locator("#twins button")
        twins.first.click()
        for i, number in enumerate(ids(twins)):
            if i:
                page.locator("#compare button").click()
            expect(page.locator("#history-id")).to_have_text(f"#{number}")
            expect(page.locator("#history-name")).to_have_text("wing-mesh-17")
            assert ids(page.locator("#history-events li")) == [
                e["id"] for e in snap["histories"][str(number)]
            ]
        page.keyboard.press("Escape")
        page.locator("#inspect").click()
        for tool in ["get_morning_handoff", "list_jobs"]:
            page.locator(f'[data-tool="{tool}"]').click()
            assert json.loads(page.locator("#mcp-output").inner_text()) == snap["mcp"][tool]
        page.locator("#mcp .close").click()
    page.locator("#reset").click()
    expect(rows).to_have_count(8)
    expect(page.locator("#brief-failed")).to_have_text("2")
    page.locator("#inspect").click()
    assert json.loads(page.locator("#mcp-output").inner_text()) == data["before"]["mcp"]["get_morning_handoff"]
    page.keyboard.press("Escape")


def check_sections(page, repo):
    page.locator('a[href="#engineering"]').click()
    with (repo / "dev/benchmark-results.csv").open() as stream:
        timings = list(csv.DictReader(stream))
    for group in "ABC":
        page.locator(f'button[data-set="{group}"]').click()
        expected = [f"{float(row['db_median_ms']):.3f} ms" for row in timings
                    if (row["jobs"], row["operation"], row["set"]) == ("1000000", "failed", group)]
        expect(page.locator(".times strong")).to_have_text(expected)
    expect(page.locator("#aggregate")).to_contain_text("2,000,060")
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.locator('a[href="#evaluation"]').click()
    expect(page.locator(".eval-results li")).to_have_count(8)
    expect(page.locator(".eval-metrics dd")).to_have_text(["10", "8", "1", "0"])
    expect(page.locator('[data-result="Corrected"]')).to_have_count(2)
    expect(page.locator('[data-result="Blocked"]')).to_have_count(1)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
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
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        for width, height in [(1440, 960), (390, 844)]:
            context = browser.new_context(viewport=dict(width=width, height=height))
            page = context.new_page()
            approved = check_files(page, base, root)
            errors, requests = [], []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
            page.on("request", lambda r: requests.append((r.method, r.url)))
            page.on("response", lambda r: errors.append(r.url) if not r.ok and r.status != 304 else None)
            page.goto(base)
            expect(page.locator("#brief-failed")).to_have_text("2")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            if args.screenshots:
                args.screenshots.mkdir(parents=True, exist_ok=True)
                page.screenshot(path=args.screenshots / f"demo-{width}.png", full_page=True)
            check_demo(page, data)
            check_sections(page, repo)
            page.locator('[data-snapshot="after"]').click()
            page.reload()
            expect(page.locator("#brief-failed")).to_have_text("2")
            expect(page.locator("#rows tr")).to_have_count(8)
            assert not errors, errors
            assert all(method == "GET" and url in approved for method, url in requests), requests
            print(base, browser.version, width, len(approved), "assets verified", len(requests), "static reads")
            context.close()
        browser.close()


if __name__ == "__main__":
    main()
