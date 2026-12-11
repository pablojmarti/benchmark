import copy
import json
import tempfile
import unittest
from pathlib import Path

from notifier import config
from notifier.message import build_message
from notifier.notify import notify
from notifier.transport import SendError, send

DEFAULTS = copy.deepcopy(config.CONFIG)


class FakeTransport:
    def __init__(self, fail_times=0):
        self.fail_times = fail_times
        self.calls = []

    def __call__(self, host, port, message, timeout):
        self.calls.append((host, port, message["to"], timeout))
        if len(self.calls) <= self.fail_times:
            raise ConnectionError("down")


class NotifierTest(unittest.TestCase):
    def tearDown(self):
        config.CONFIG.clear()
        config.CONFIG.update(DEFAULTS)

    def test_build_message(self):
        msg = build_message("a@x.org", "Hi", "Body")
        self.assertEqual(msg, {"from": "noreply@example.com", "to": "a@x.org", "subject": "[notify] Hi", "body": "Body"})
        with self.assertRaises(ValueError):
            build_message("nobody", "Hi", "Body")

    def test_send_retries(self):
        t = FakeTransport(fail_times=2)
        self.assertEqual(send(build_message("a@x.org", "s", "b"), t), 3)
        self.assertEqual(t.calls[0], ("localhost", 25, "a@x.org", 10.0))

    def test_send_gives_up(self):
        with self.assertRaises(SendError):
            send(build_message("a@x.org", "s", "b"), FakeTransport(fail_times=99))

    def test_load_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "s.json"
            path.write_text(json.dumps({"smtp_host": "mail.example.org", "retries": 0}))
            config.load_config(path)
            t = FakeTransport()
            send(build_message("a@x.org", "s", "b"), t)
            self.assertEqual(t.calls[0][0], "mail.example.org")
            path.write_text(json.dumps({"bogus": 1}))
            with self.assertRaises(ValueError):
                config.load_config(path)

    def test_notify(self):
        config.CONFIG["retries"] = 1
        t = FakeTransport(fail_times=3)
        report = notify(["a@x.org", "b@x.org", "c@x.org"], "s", "b", t)
        self.assertEqual(report, {"sent": ["b@x.org", "c@x.org"], "failed": ["a@x.org"], "attempts": 5, "dry_run": False})

    def test_dry_run(self):
        config.CONFIG["dry_run"] = True
        t = FakeTransport()
        report = notify(["a@x.org"], "s", "b", t)
        self.assertEqual(t.calls, [])
        self.assertEqual(report, {"sent": ["a@x.org"], "failed": [], "attempts": 0, "dry_run": True})


if __name__ == "__main__":
    unittest.main()
