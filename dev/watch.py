"""Watch the handoff for open questions. By default only print to the terminal."""

import argparse
import getpass
import hashlib
import http.client
import json
import math
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlencode
import warnings


ROOT = Path(__file__).resolve().parents[1]
CHECKOUT = hashlib.sha256(str(ROOT).encode()).hexdigest()[:16]
STATE = Path.home() / ".local/state/aftersweep" / f"{CHECKOUT}.json"
QUESTION = r"Q(?!000)[0-9]{3}"
ALERT = re.compile(rf"ALERT ({QUESTION}) (P[1-5]) (DESIGN|BLOCKER|SAFETY)")
RESOLVED = re.compile(rf"RESOLVED ({QUESTION})")


def open_questions(path):
    alerts = {}
    resolved = set()
    for line in path.read_text(encoding="utf-8").split("\n"):
        if match := ALERT.fullmatch(line):
            alerts.setdefault(match[1], " ".join(match.groups()))
        elif match := RESOLVED.fullmatch(line):
            resolved.add(match[1])
    return {key: text for key, text in alerts.items() if key not in resolved}


def read_state(path):
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"dry": {}, "live": {}}
    if not isinstance(state, dict) or state.keys() != {"dry", "live"}:
        raise ValueError
    for seen in state.values():
        if not isinstance(seen, dict):
            raise ValueError
        for key, stamp in seen.items():
            if not re.fullmatch(QUESTION, key):
                raise ValueError
            if type(stamp) not in (float, int) or not math.isfinite(stamp):
                raise ValueError
    return state


def claim_question(args):
    questions = open_questions(args.handoff)
    state = read_state(args.state)
    seen = state["live" if args.macos or args.pushover else "dry"]
    now = time.time()
    if seen and now - max(seen.values()) < 60:
        return None
    for key, message in questions.items():
        if key in seen:
            continue
        # Persist before delivery so an interrupted request cannot be replayed.
        seen[key] = now
        args.state.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(mode="w", dir=args.state.parent, delete=False) as f:
            json.dump(state, f)
        Path(f.name).replace(args.state)
        return message
    return None


def credentials():
    if not sys.stdin.isatty():
        return None
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            token = getpass.getpass("Pushover app token: ").strip()
            user = getpass.getpass("Pushover user key: ").strip()
            if token and user:
                return token, user
    except (EOFError, OSError, getpass.GetPassWarning):
        pass
    return None


def pushover(message, keys):
    if not keys:
        return False
    connection = http.client.HTTPSConnection("api.pushover.net", timeout=10)
    try:
        body = urlencode({"token": keys[0], "user": keys[1], "message": message})
        connection.request(
            "POST", "/1/messages.json", body,
            {"Content-Type": "application/x-www-form-urlencoded"},
        )
        response = connection.getresponse()
        return response.status == 200 and json.loads(response.read())["status"] == 1
    finally:
        connection.close()


def macos(message):
    if sys.platform != "darwin":
        return False
    script = "on run argv\n display notification (item 1 of argv)\nend run"
    result = subprocess.run(
        ["/usr/bin/osascript", "-e", script, message], timeout=10, stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    return result.returncode == 0


def notify(channel, *args):
    try:
        if channel(*args):
            return
    except Exception:
        # Transport exceptions can include request data.
        pass
    print(f"{channel.__name__} unavailable. Check the terminal.", file=sys.stderr)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--once", action="store_true", help="scan once and exit")
    parser.add_argument("--macos", action="store_true", help="enable macOS notifications")
    parser.add_argument("--pushover", action="store_true", help="prompt for Pushover credentials")
    parser.add_argument("--handoff", type=Path, default=ROOT / "handoff.md")
    parser.add_argument("--state", type=Path, default=STATE)
    args = parser.parse_args(argv)
    keys = credentials() if args.pushover else None
    while True:
        try:
            message = claim_question(args)
        except (OSError, ValueError, OverflowError):
            print("Cannot read handoff or update watcher state.", file=sys.stderr)
            return 1
        if message:
            print(message, flush=True)
            if args.macos:
                notify(macos, message)
            if args.pushover:
                notify(pushover, message, keys)
        if args.once:
            return 0
        time.sleep(5)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
