"""Optional Chromium probe against the committed C population."""

import json
import os
from statistics import median
from time import perf_counter
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright


def heap(cdp):
    cdp.send("HeapProfiler.collectGarbage")
    return cdp.send("Runtime.getHeapUsage")["usedSize"]


n = int(os.environ["SCALE"])
with sync_playwright() as playwright:
    browser = playwright.chromium.launch()
    page = browser.new_page()
    cdp = page.context.new_cdp_session(page)
    requests = []
    page.on("request", lambda request: requests.append(urlsplit(request.url))
            if "/api/" in request.url else None)
    page.goto("http://frontend:8080/")
    rows = page.locator("tr[data-id]")
    expect(rows).to_have_count(25)
    expect(page.locator("#brief-total")).to_have_text(str(n // 5), timeout=20000)
    before = heap(cdp)
    timings = []
    for step in range(1, 7):
        started = perf_counter()
        page.locator("#next").click()
        expect(rows.first).to_have_attribute("data-id", str(n - 25 * step))
        timings.append((perf_counter() - started) * 1000)
        ids = rows.evaluate_all("rs => rs.map(r => Number(r.dataset.id))")
        assert ids == list(range(n - step * 25, n - (step + 1) * 25, -1))
    after = heap(cdp)
    jobs = [parse_qs(url.query) for url in requests if url.path == "/api/jobs/"]
    assert len(requests) == 8 and len(jobs) == 7
    assert sum(url.path == "/api/handoff/" for url in requests) == 1
    assert all(q["limit"] == ["25"] for q in jobs)
    assert "cursor" not in jobs[0] and len({q["cursor"][0] for q in jobs[1:]}) == 6
    samples = timings[1:]
    print(json.dumps(dict(scale=n, chromium=browser.version, job_requests=len(jobs),
                          reports=1, rows=rows.count(), heap_bytes=[before, after],
                          next_ms=[min(samples), median(samples), max(samples)])))
    browser.close()
