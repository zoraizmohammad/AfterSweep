"""Read the existing REST fixture through the browser origin from the MCP image."""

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

    def handle_starttag(self, tag, attrs):
        fields = dict(attrs)
        if tag == "link" and fields.get("rel") == "stylesheet":
            self.styles.append(fields["href"])
        if tag == "script" and fields.get("type") == "module":
            self.modules.append(fields["src"])


if not __debug__:
    raise RuntimeError("The frontend smoke check requires Python assertions.")

with httpx.Client(base_url=ORIGIN, timeout=5, trust_env=False) as http:
    home = http.get("/").raise_for_status()
    assert home.headers["content-type"].startswith("text/html") and "AfterSweep" in home.text
    assets = Assets()
    assets.feed(home.text)
    assert assets.styles and assets.modules
    for path in assets.styles + assets.modules:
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
    report = http.get("/api/handoff/").raise_for_status().json()
    assert report["failure_events"] == 3 and report["affected_now"]["FAILED"] == 2
    assert {row["id"] for row in report["open_examples"]} == {row["id"] for row in direct["results"]}
    assert http.get("/mcp").status_code == 404
    print("Frontend served HTML, CSS and JavaScript. Filtered pages and handoff matched Django. No MCP route.")
