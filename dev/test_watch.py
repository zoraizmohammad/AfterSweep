"""Exercise the optional watcher with temporary files and fake delivery only."""

import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs

import watch


class WatchTests(unittest.TestCase):
    def stub(self, target, **kwargs):
        replacement = patch(target, **kwargs)
        self.addCleanup(replacement.stop)
        return replacement.start()

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.handoff = Path(directory.name) / "handoff.md"
        self.state = Path(directory.name) / "state.json"
        self.handoff.write_text("private notes\nALERT Q001 P1 DESIGN\n")
        self.clock = self.stub("time.time", return_value=1_700_000_000)
        self.stdin = self.stub("sys.stdin")
        self.stdin.isatty.return_value = True
        self.password = self.stub("getpass.getpass", side_effect=["fake-token", "fake-key"])
        self.stub("sys.platform", new="darwin")
        self.mac = self.stub("subprocess.run")
        self.mac.return_value.returncode = 0
        self.https = self.stub("http.client.HTTPSConnection")
        response = self.https.return_value.getresponse.return_value
        response.status = 200
        response.read.return_value = b'{"status":1}'

    def poll(self, *flags, expected=0):
        args = ["--once", "--handoff", str(self.handoff), "--state", str(self.state)]
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            result = watch.main(args + list(flags))
        self.assertEqual(result, expected)
        state = self.state.read_text() if self.state.exists() else ""
        for private in ("private notes", "fake-token", "fake-key"):
            self.assertNotIn(private, out.getvalue() + err.getvalue() + state)
        return out.getvalue(), err.getvalue()

    def test_default_dry_run_is_private_and_does_not_consume_live_alert(self):
        before = self.handoff.read_text()
        self.assertIn("Q001 P1 DESIGN", self.poll()[0])
        self.password.assert_not_called()
        self.mac.assert_not_called()
        self.https.assert_not_called()
        self.assertEqual(self.poll("--macos")[1], "")
        self.clock.return_value += 60
        self.assertFalse(self.poll("--macos")[0])
        self.mac.assert_called_once()
        command = self.mac.call_args.args[0]
        self.assertEqual(command[0], "/usr/bin/osascript")
        self.assertEqual(command[-1], "Q001 P1 DESIGN")
        self.assertNotIn("private notes", repr(command))
        self.assertEqual(self.handoff.read_text(), before)

    def test_only_exact_unresolved_records_can_trigger_delivery(self):
        self.handoff.write_text("\n".join([
            "ALERT Q000 P1 DESIGN", "ALERT Q1000 P1 DESIGN", "ALERT Q٠٠١ P1 DESIGN",
            "ALERT Q002 P0 SAFETY", "ALERT Q003 P6 DESIGN", "ALERT Q004 P2 OTHER",
            " ALERT Q005 P1 DESIGN", "ALERT Q006  P2 BLOCKER", "ALERT Q007 P3 DESIGN ",
            "ALERT Q008 P1 DESIGN private notes", "`ALERT Q009 P3 SAFETY`",
            "RESOLVED Q010", "ALERT Q010 P3 SAFETY",
            "ALERT Q011 P2 BLOCKER", "RESOLVED Q011", "ALERT Q011 P2 BLOCKER",
        ]), encoding="utf-8")
        self.poll("--macos", "--pushover")
        self.mac.assert_not_called()
        self.https.assert_not_called()

    def test_restart_suppresses_duplicates_and_defers_excess_for_a_minute(self):
        self.handoff.write_text("ALERT Q001 P1 DESIGN\n" * 2 + "ALERT Q002 P3 BLOCKER\n")
        first, _ = self.poll()
        self.assertEqual(first.count("Q001 P1 DESIGN"), 1)
        self.assertNotIn("Q002", first)
        self.clock.return_value += 59
        self.assertFalse(self.poll()[0])
        self.clock.return_value += 1
        self.assertIn("Q002 P3 BLOCKER", self.poll()[0])
        self.clock.return_value += 60
        self.assertFalse(self.poll()[0])

    def test_pushover_receives_only_the_validated_message(self):
        self.handoff.write_text("private notes\nALERT Q999 P5 SAFETY\n")
        self.assertEqual(self.poll("--pushover")[1], "")
        self.assertEqual(self.password.call_count, 2)
        self.assertEqual(self.https.call_args.args[0], "api.pushover.net")
        request = self.https.return_value.request
        request.assert_called_once()
        args, kwargs = request.call_args
        self.assertEqual(args[:2], ("POST", "/1/messages.json"))
        body = args[2] if len(args) > 2 else kwargs["body"]
        self.assertEqual(parse_qs(body), {
            "message": ["Q999 P5 SAFETY"], "token": ["fake-token"], "user": ["fake-key"],
        })

    def test_no_tty_means_terminal_fallback_without_credentials(self):
        self.stdin.isatty.return_value = False
        out, err = self.poll("--pushover")
        self.assertIn("Q001 P1 DESIGN", out)
        self.assertTrue(err)
        self.password.assert_not_called()
        self.https.assert_not_called()

    def test_non_macos_falls_back_without_launching_a_process(self):
        with patch("sys.platform", "linux"):
            out, err = self.poll("--macos")
        self.assertIn("Q001 P1 DESIGN", out)
        self.assertTrue(err)
        self.mac.assert_not_called()

    def test_failed_channels_fall_back_without_disclosing_error_details(self):
        self.mac.side_effect = OSError("private notes")
        self.https.side_effect = OSError("fake-token")
        out, err = self.poll("--macos", "--pushover")
        self.mac.assert_called_once()
        self.https.assert_called_once()
        self.assertIn("Q001 P1 DESIGN", out)
        self.assertTrue(err)

    def test_unreadable_sources_cannot_trigger_notifications(self):
        self.state.write_text("invalid state")
        self.poll("--macos", expected=1)
        self.state.unlink()
        self.handoff.unlink()
        self.poll("--macos", expected=1)
        self.mac.assert_not_called()


if __name__ == "__main__":
    unittest.main()
