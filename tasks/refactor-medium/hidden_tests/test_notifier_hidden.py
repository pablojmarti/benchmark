"""Hidden tests for refactor-medium. Grade: all must pass."""

import ast
import dataclasses
import importlib
import inspect
import json

import pytest

DEFAULTS = {
    "smtp_host": "localhost", "smtp_port": 25, "sender": "noreply@example.com",
    "subject_prefix": "[notify] ", "retries": 3, "timeout_s": 10.0, "dry_run": False,
}
MODULES = ["notifier.config", "notifier.message", "notifier.transport", "notifier.notify"]


def mod(name):
    return importlib.import_module(name)


class FakeTransport:
    def __init__(self, fail_times=0):
        self.fail_times = fail_times
        self.calls = []

    def __call__(self, host, port, message, timeout):
        self.calls.append((host, port, message["to"], timeout))
        if len(self.calls) <= self.fail_times:
            raise ConnectionError("down")


@pytest.fixture
def Settings():
    return mod("notifier.config").Settings


# --- Settings -----------------------------------------------------------------------

def test_settings_is_frozen_dataclass_with_defaults(Settings):
    assert dataclasses.is_dataclass(Settings)
    s = Settings()
    assert {f.name: getattr(s, f.name) for f in dataclasses.fields(s)} == DEFAULTS
    with pytest.raises(dataclasses.FrozenInstanceError):
        s.retries = 7


def test_from_file(Settings, tmp_path):
    path = tmp_path / "s.json"
    path.write_text(json.dumps({"smtp_host": "mail.example.org", "retries": 0, "dry_run": True}))
    s = Settings.from_file(path)
    assert isinstance(s, Settings)
    assert (s.smtp_host, s.retries, s.dry_run, s.smtp_port) == ("mail.example.org", 0, True, 25)
    assert Settings() == Settings(**DEFAULTS)  # defaults untouched


def test_from_file_unknown_key(Settings, tmp_path):
    path = tmp_path / "s.json"
    path.write_text(json.dumps({"smtp_host": "h", "bogus": 1}))
    with pytest.raises(ValueError):
        Settings.from_file(path)


def test_from_file_is_classmethod(Settings):
    assert isinstance(inspect.getattr_static(Settings, "from_file"), classmethod)


# --- old global API gone -------------------------------------------------------------

def test_config_global_removed():
    config = mod("notifier.config")
    assert not hasattr(config, "CONFIG")
    assert not hasattr(config, "load_config")


def test_no_global_statements(workdir):
    for path in sorted((workdir / "notifier").rglob("*.py")):
        tree = ast.parse(path.read_text())
        assert not any(isinstance(n, ast.Global) for n in ast.walk(tree)), f"global used in {path.name}"


def test_no_mutable_settings_state_in_modules():
    for name in MODULES:
        for attr, value in vars(mod(name)).items():
            if isinstance(value, dict):
                assert not (set(value) & set(DEFAULTS)), f"{name}.{attr} looks like a settings dict"


def test_no_module_reads_config_dict(workdir):
    for path in sorted((workdir / "notifier").rglob("*.py")):
        assert "CONFIG" not in {n.id for n in ast.walk(ast.parse(path.read_text())) if isinstance(n, ast.Name)}


# --- new signatures ------------------------------------------------------------------

@pytest.mark.parametrize("module, func, params", [
    ("notifier.message", "build_message", ["settings", "to", "subject", "body"]),
    ("notifier.transport", "send", ["settings", "message", "transport"]),
    ("notifier.notify", "notify", ["settings", "users", "subject", "body", "transport"]),
])
def test_signatures(module, func, params):
    sig = inspect.signature(getattr(mod(module), func))
    assert list(sig.parameters)[: len(params)] == params


# --- behaviour with explicit settings -----------------------------------------------

def test_build_message(Settings):
    build = mod("notifier.message").build_message
    s = Settings(sender="bot@x.org", subject_prefix="")
    assert build(s, "a@x.org", "Hi", "Body") == {"from": "bot@x.org", "to": "a@x.org", "subject": "Hi", "body": "Body"}
    assert build(Settings(), "a@x.org", "Hi", "B")["subject"] == "[notify] Hi"
    with pytest.raises(ValueError):
        build(Settings(), "nobody", "Hi", "Body")


def test_send_uses_settings(Settings):
    build, send = mod("notifier.message").build_message, mod("notifier.transport").send
    s = Settings(smtp_host="h", smtp_port=2525, timeout_s=1.5, retries=2)
    t = FakeTransport(fail_times=2)
    assert send(s, build(s, "a@x.org", "s", "b"), t) == 3
    assert t.calls == [("h", 2525, "a@x.org", 1.5)] * 3


def test_send_gives_up(Settings):
    build, transport = mod("notifier.message").build_message, mod("notifier.transport")
    s = Settings(retries=1)
    t = FakeTransport(fail_times=99)
    with pytest.raises(transport.SendError):
        transport.send(s, build(s, "a@x.org", "s", "b"), t)
    assert len(t.calls) == 2


def test_send_dry_run(Settings):
    build, send = mod("notifier.message").build_message, mod("notifier.transport").send
    t = FakeTransport()
    assert send(Settings(dry_run=True), build(Settings(), "a@x.org", "s", "b"), t) == 0
    assert t.calls == []


def test_notify_report(Settings):
    notify = mod("notifier.notify").notify
    t = FakeTransport(fail_times=3)
    report = notify(Settings(retries=1), ["a@x.org", "b@x.org", "c@x.org"], "s", "b", t)
    assert report == {"sent": ["b@x.org", "c@x.org"], "failed": ["a@x.org"], "attempts": 5, "dry_run": False}


def test_notify_dry_run(Settings):
    notify = mod("notifier.notify").notify
    t = FakeTransport()
    assert notify(Settings(dry_run=True), ["a@x.org", "b@x.org"], "s", "b", t) == {
        "sent": ["a@x.org", "b@x.org"], "failed": [], "attempts": 0, "dry_run": True}
    assert t.calls == []


def test_two_settings_side_by_side(Settings):
    # Interleaved use of two settings objects must not leak values between them.
    notify = mod("notifier.notify").notify
    a, b = Settings(smtp_host="a-host", retries=0), Settings(smtp_host="b-host", retries=5, dry_run=False)
    ta, tb = FakeTransport(fail_times=1), FakeTransport(fail_times=1)
    ra = notify(a, ["x@x.org"], "s", "b", ta)
    rb = notify(b, ["y@x.org"], "s", "b", tb)
    ra2 = notify(a, ["z@x.org"], "s", "b", ta)
    assert ra == {"sent": [], "failed": ["x@x.org"], "attempts": 1, "dry_run": False}
    assert rb == {"sent": ["y@x.org"], "failed": [], "attempts": 2, "dry_run": False}
    assert ra2 == {"sent": ["z@x.org"], "failed": [], "attempts": 1, "dry_run": False}
    assert {c[0] for c in ta.calls} == {"a-host"} and {c[0] for c in tb.calls} == {"b-host"}
