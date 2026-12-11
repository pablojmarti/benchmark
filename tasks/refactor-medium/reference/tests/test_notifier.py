import dataclasses
import json
import tempfile
import unittest
from pathlib import Path

from notifier.config import Settings
from notifier.message import build_message
from notifier.notify import notify
from notifier.transport import SendError, send


class FakeTransport:
    def __init__(self, fail_times=0):
        self.fail_times = fail_times
        self.calls = []

    def __call__(self, host, port, message, timeout):
        self.calls.append((host, port, message["to"], timeout))
        if len(self.calls) <= self.fail_times:
            raise ConnectionError("down")


class NotifierTest(unittest.TestCase):
    def test_build_message(self):
        msg = build_message(Settings(), "a@x.org", "Hi", "Body")
        self.assertEqual(msg, {"from": "noreply@example.com", "to": "a@x.org", "subject": "[notify] Hi", "body": "Body"})
        with self.assertRaises(ValueError):
            build_message(Settings(), "nobody", "Hi", "Body")

    def test_send_retries(self):
        s = Settings()
        t = FakeTransport(fail_times=2)
        self.assertEqual(send(s, build_message(s, "a@x.org", "s", "b"), t), 3)
        self.assertEqual(t.calls[0], ("localhost", 25, "a@x.org", 10.0))

    def test_send_gives_up(self):
        s = Settings()
        with self.assertRaises(SendError):
            send(s, build_message(s, "a@x.org", "s", "b"), FakeTransport(fail_times=99))

    def test_from_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "s.json"
            path.write_text(json.dumps({"smtp_host": "mail.example.org", "retries": 0}))
            s = Settings.from_file(path)
            t = FakeTransport()
            send(s, build_message(s, "a@x.org", "s", "b"), t)
            self.assertEqual(t.calls[0][0], "mail.example.org")
            path.write_text(json.dumps({"bogus": 1}))
            with self.assertRaises(ValueError):
                Settings.from_file(path)

    def test_notify(self):
        t = FakeTransport(fail_times=3)
        report = notify(Settings(retries=1), ["a@x.org", "b@x.org", "c@x.org"], "s", "b", t)
        self.assertEqual(report, {"sent": ["b@x.org", "c@x.org"], "failed": ["a@x.org"], "attempts": 5, "dry_run": False})

    def test_dry_run(self):
        t = FakeTransport()
        report = notify(Settings(dry_run=True), ["a@x.org"], "s", "b", t)
        self.assertEqual(t.calls, [])
        self.assertEqual(report, {"sent": ["a@x.org"], "failed": [], "attempts": 0, "dry_run": True})

    def test_frozen(self):
        with self.assertRaises(dataclasses.FrozenInstanceError):
            Settings().retries = 5


if __name__ == "__main__":
    unittest.main()
