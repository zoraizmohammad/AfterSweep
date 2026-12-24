"""Read the existing REST fixture through the browser origin from the MCP image."""

from datetime import datetime, timedelta
from html.parser import HTMLParser
from urllib.parse import urljoin

import httpx


ORIGIN = "http://frontend:8080"
JOBS = "/api/jobs/"


class Assets(HTMLParser):
    def __init__(self):
        super().__init__()
        self.styles = []
        self.modules = []
        self.dialogs = set()
        self.forms = 0
        self.buttons = set()
        self.ids = set()

    def handle_starttag(self, tag, attrs):
        fields = dict(attrs)
        if "id" in fields:
            self.ids.add(fields["id"])
        if tag == "link" and fields.get("rel") == "stylesheet":
            self.styles.append(fields["href"])
        if tag == "script" and fields.get("type") == "module":
            self.modules.append(fields["src"])
        if tag == "dialog":
            self.dialogs.add(fields.get("id"))
        if tag == "form":
            self.forms += 1
        if tag == "button":
            self.buttons.add(fields.get("id"))
            self.buttons.update(fields.get("class", "").split())


if not __debug__:
    raise RuntimeError("The frontend smoke check requires Python assertions.")

with httpx.Client(base_url=ORIGIN, timeout=5, trust_env=False) as http:
    home = http.get("/").raise_for_status()
    assert home.headers["content-type"].startswith("text/html") and "AfterSweep" in home.text
    assets = Assets()
    assets.feed(home.text)
    assert assets.styles and assets.modules
    assert {"create-dialog", "status-dialog", "delete-dialog", "history-dialog"} <= assets.dialogs
    assert assets.forms >= 3
    assert {"new-job", "change-status", "delete-job"} <= assets.buttons
    assert {"handoff", "brief-state", "brief-data", "brief-lead", "brief-examples"} <= assets.ids
    # Imported modules are served separately from the HTML entry point.
    for path in assets.styles + assets.modules + ["/actions.js", "/handoff.js", "/report.js", "/history.js"]:
        url = urljoin(str(home.url), path)
        assert url.startswith(ORIGIN + "/")
        asset = http.get(url).raise_for_status()
        mime = asset.headers["content-type"].split(";")[0]
        expected = {"text/css"} if path in assets.styles else {"application/javascript", "text/javascript"}
        assert mime in expected and asset.content.strip(), path

    # Use Django's signed cursor through the proxy and verify both duplicate IDs.
    direct = http.get("http://backend:8000" + JOBS, params={"status": "FAILED"}).raise_for_status().json()
    first = http.get(JOBS, params={"status": "FAILED", "limit": 1}).raise_for_status().json()
    assert len(first["results"]) == 1 and first["next_cursor"]
    last = http.get(JOBS, params={"cursor": first["next_cursor"]}).raise_for_status().json()
    assert len(last["results"]) == 1 and last["next_cursor"] is None
    assert first["results"] + last["results"] == direct["results"]
    for job in direct["results"]:
        history = f"{JOBS}{job['id']}/history/"
        newest = http.get(history, params={"limit": 1}).raise_for_status().json()
        assert newest["job"] == job and newest["next_cursor"]
        older = http.get(history, params={"cursor": newest["next_cursor"]}).raise_for_status().json()
        assert older["job"] == job and older["next_cursor"] is None
        events = newest["results"] + older["results"]
        assert [row["status_type"] for row in events] == ["FAILED", "PENDING"]
        assert events[0]["id"] != events[1]["id"]
    report = http.get("/api/handoff/").raise_for_status().json()
    start, end = (datetime.fromisoformat(report[field]) for field in ("start", "end"))
    assert start.utcoffset() == end.utcoffset() == timedelta(0)
    assert end - start == timedelta(hours=24)
    assert report["failure_events"] == report["affected_jobs"] == 3
    assert report["affected_now"] == {"PENDING": 0, "RUNNING": 0, "COMPLETED": 1, "FAILED": 2}
    assert report["current"]["FAILED"] == 2 and report["truncated"] is False
    assert len(report["open_examples"]) == 2
    for row in report["open_examples"]:
        assert start <= datetime.fromisoformat(row["status_timestamp"]) < end
    assert {row["id"] for row in report["open_examples"]} == {row["id"] for row in direct["results"]}
    assert http.get("/mcp").status_code == 404
    print("Frontend served HTML, CSS and JavaScript. Filtered pages, histories and handoff matched Django. No MCP route.")
