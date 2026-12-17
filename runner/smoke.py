"""Phase 1 smoke test: each harness writes and runs hello.py unattended.

Usage:
    uv run runner/smoke.py            # real run; reads the key from the Keychain
    uv run runner/smoke.py --dry-run  # no key, no network: print the commands only
    uv run runner/smoke.py --capture  # also record the request settings each harness sends

--capture puts a local logging proxy between each harness and the server. It saves
each request's settings (temperature, max_tokens, thinking, ...) to <name>.capture.jsonl,
never the auth headers or the message text, and prints a side-by-side summary.

Run the real mode yourself (in your terminal, or `! uv run runner/smoke.py` in a session).
Agents must not trigger the Keychain lookup.

Prints one pass/fail line per harness and exits 0 only if all pass.
Transcripts (redacted) go to runs/smoke/<timestamp>/.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import tomllib
import urllib.error
import urllib.parse
import urllib.request
from http.client import HTTPConnection, HTTPSConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from benchconfig import MODEL_CONFIG, load_model_config

ROOT = Path(__file__).resolve().parent.parent
TIMEOUT_S = 300
PROMPT = (
    "Create a file named hello.py in the current directory that prints exactly "
    "'Hello, world!' (without quotes). Then run it with python3 to check it works."
)
EXPECTED_OUTPUT = "Hello, world!"
# Strings that would show personal Pi setup leaking into the stock run.
PI_LEAK_MARKERS = ("gondolin", "herdr", ".pi/agent")


# --- capture proxy -----------------------------------------------------------------

# Request body fields that hold conversation content; never logged.
CAPTURE_SKIP = {"messages", "system", "tools", "input", "prompt", "metadata", "contents", "instructions"}
# Settings compared across harnesses in the summary.
CAPTURE_KEYS = (
    "model", "temperature", "top_p", "top_k", "min_p", "presence_penalty", "repetition_penalty",
    "max_tokens", "max_completion_tokens", "reasoning_effort", "reasoning", "thinking",
    "output_config", "chat_template_kwargs", "enable_thinking", "stream", "stream_options",
)
HOP_HEADERS = {"host", "content-length", "connection", "keep-alive", "transfer-encoding",
               "accept-encoding", "proxy-connection", "te", "upgrade"}


def start_capture_proxy(upstream: str, log_path: Path, key: str) -> ThreadingHTTPServer:
    """Forward every request to `upstream` (streaming), logging request settings to log_path."""
    up = urllib.parse.urlsplit(upstream)
    lock = threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args):  # keep stderr quiet
            pass

        def _record(self, body: bytes, status: int) -> None:
            entry: dict = {"ts": round(time.time(), 3), "method": self.command, "path": self.path, "status": status}
            if body:
                try:
                    data = json.loads(body)
                except (json.JSONDecodeError, UnicodeDecodeError):
                    data = None
                if isinstance(data, dict):
                    entry["fields"] = {k: v for k, v in data.items() if k not in CAPTURE_SKIP}
                    entry["n_messages"] = len(data.get("messages") or [])
                    entry["n_tools"] = len(data.get("tools") or [])
            line, leaked = redact(json.dumps(entry, sort_keys=True), key, endpoint_strings(upstream))
            if leaked:
                print("WARNING: API key found in a request body; redacted in the capture.", file=sys.stderr)
            with lock, log_path.open("a") as f:
                f.write(line + "\n")

        def _forward(self) -> None:
            body = self.rfile.read(int(self.headers.get("content-length") or 0))
            headers = {k: v for k, v in self.headers.items() if k.lower() not in HOP_HEADERS}
            headers["Host"] = up.netloc
            if body:
                headers["Content-Length"] = str(len(body))
            conn_cls = HTTPSConnection if up.scheme == "https" else HTTPConnection
            conn = conn_cls(up.netloc, timeout=TIMEOUT_S)
            try:
                conn.request(self.command, up.path.rstrip("/") + self.path, body=body or None, headers=headers)
                resp = conn.getresponse()
            except Exception as e:
                self._record(body, 502)
                self.send_error(502, f"upstream error: {type(e).__name__}")
                return
            self._record(body, resp.status)
            self.send_response(resp.status)
            for k, v in resp.getheaders():
                if k.lower() not in HOP_HEADERS:
                    self.send_header(k, v)
            no_body = self.command == "HEAD" or resp.status in (204, 304)
            if not no_body:
                self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            if not no_body:
                while chunk := resp.read1(65536):  # pass SSE through as it arrives
                    self.wfile.write(f"{len(chunk):x}\r\n".encode() + chunk + b"\r\n")
                    self.wfile.flush()
                self.wfile.write(b"0\r\n\r\n")
            conn.close()

        do_GET = do_POST = do_PUT = do_DELETE = do_PATCH = do_HEAD = _forward

    class QuietServer(ThreadingHTTPServer):
        def handle_error(self, request, client_address):  # clients closing idle keep-alive sockets
            if not isinstance(sys.exc_info()[1], (ConnectionResetError, BrokenPipeError)):
                super().handle_error(request, client_address)

    server = QuietServer(("127.0.0.1", 0), Handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def summarize_capture(paths: dict[str, Path]) -> None:
    """Print, per setting, the distinct values each harness sent on its POST requests."""
    seen: dict[str, dict[str, set[str]]] = {}
    counts: dict[str, int] = {}
    other: dict[str, set[str]] = {}
    for name, path in paths.items():
        rows = [json.loads(l) for l in path.read_text().splitlines()] if path.exists() else []
        posts = [r for r in rows if r["method"] == "POST" and "fields" in r]
        counts[name] = len(posts)
        other[name] = set()
        for r in posts:
            f = r["fields"]
            for k in CAPTURE_KEYS:
                seen.setdefault(k, {}).setdefault(name, set()).add(json.dumps(f[k], sort_keys=True) if k in f else "-")
            other[name] |= set(f) - set(CAPTURE_KEYS)
    names = list(paths)
    print("\ncaptured request settings ('-' = not sent; several values = differed between requests)")
    print(f"  {'requests':<22}" + "".join(f"{counts[n]:<34}" for n in names))
    for k in CAPTURE_KEYS:
        vals = seen.get(k, {})
        if all(vals.get(n, {"-"}) == {"-"} for n in names):
            continue
        cells = [" | ".join(sorted(vals.get(n, {"-"})))[:32] for n in names]
        flag = "" if len({tuple(sorted(vals.get(n, {"-"}))) for n in names}) == 1 else "   <- differs"
        print(f"  {k:<22}" + "".join(f"{c:<34}" for c in cells) + flag)
    for n in names:
        if other[n]:
            print(f"  other fields from {n}: {', '.join(sorted(other[n]))}")


def load_config(model_config: Path = MODEL_CONFIG) -> tuple[dict, dict]:
    model = load_model_config(model_config)
    harnesses = tomllib.loads((ROOT / "config/harnesses.toml").read_text())
    return model, harnesses


def read_key(service: str) -> str:
    out = subprocess.run(
        ["security", "find-generic-password", "-s", service, "-w"],
        capture_output=True, text=True,
    )
    if out.returncode != 0 or not out.stdout.strip():
        sys.exit(f"FAIL: no Keychain item for service '{service}'. Add it in your own terminal.")
    return out.stdout.strip()


def endpoint_strings(base_url: str) -> list[str]:
    """The endpoint URL and its hostname: both kept out of anything saved in the (public) repo."""
    base = base_url.rstrip("/")
    host = urllib.parse.urlsplit(base).hostname or ""
    return [s for s in (base, host) if s]


def redact(text: str, key: str, endpoint: list[str] = ()) -> tuple[str, bool]:
    """Replace the key with <REDACTED> and the endpoint strings with <ENDPOINT>.

    Returns (text, key_found). Endpoint strings are replaced silently.
    """
    found = bool(key) and key in text
    if found:
        text = text.replace(key, "<REDACTED>")
    for s in endpoint:
        text = text.replace(s, "<ENDPOINT>")
    return text, found


def base_env() -> dict[str, str]:
    """Minimal env for child processes. Nothing inherited from my shell except basics."""
    keep = ("PATH", "HOME", "USER", "LANG", "TMPDIR", "TERM")
    env = {k: os.environ[k] for k in keep if k in os.environ}
    # Drop the runner's own venv (uv run prepends it) so harnesses get the system python3.
    venv = str(ROOT / ".venv")
    env["PATH"] = os.pathsep.join(p for p in env.get("PATH", "").split(os.pathsep) if not p.startswith(venv))
    return env


def fill(args: list[str], values: dict[str, str]) -> list[str]:
    return [a.format(**values) for a in args]


# --- endpoint probe ---------------------------------------------------------------

def http(method: str, url: str, key: str, body: dict | None, headers: dict) -> tuple[int, str]:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("content-type", "application/json")
    req.add_header("user-agent", "bench-runner/0.1")  # Cloudflare returns 403 for the default Python-urllib UA
    for k, v in headers.items():
        req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, r.read().decode(errors="replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode(errors="replace")
    except Exception as e:  # network errors are results too
        return 0, type(e).__name__


def probe(model_cfg: dict, key: str) -> dict:
    base = model_cfg["endpoint"]["base_url"].rstrip("/")
    model_id = model_cfg["model"]["id"]
    auth = {"authorization": f"Bearer {key}"}

    status, body = http("GET", f"{base}/v1/models", key, None, auth)
    ids = []
    if status == 200:
        try:
            ids = [m.get("id") for m in json.loads(body).get("data", [])]
        except json.JSONDecodeError:
            pass
    alias_ok = model_id in ids

    msg_status, _ = http(
        "POST", f"{base}/v1/messages", key,
        {"model": model_id, "max_tokens": 16, "messages": [{"role": "user", "content": "Say ok."}]},
        {**auth, "x-api-key": key, "anthropic-version": "2023-06-01"},
    )
    return {"models_status": status, "alias_ok": alias_ok, "messages_status": msg_status}


# --- harness runs -----------------------------------------------------------------

def run_child(cmd: list[str], env: dict, cwd: Path) -> tuple[str, str, int | None, float]:
    """Run with a hard timeout; kill the whole process group on timeout."""
    start = time.monotonic()
    p = subprocess.Popen(
        cmd, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True,
    )
    try:
        out, err = p.communicate(timeout=TIMEOUT_S)
        code: int | None = p.returncode
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGKILL)
        out, err = p.communicate()
        code = None
    return out, err, code, time.monotonic() - start


def check_hello(workdir: Path) -> str | None:
    f = workdir / "hello.py"
    if not f.exists():
        return "hello.py not created"
    r = subprocess.run([sys.executable, str(f)], capture_output=True, text=True, timeout=30)
    if r.stdout.strip() != EXPECTED_OUTPUT:
        return f"hello.py printed {r.stdout.strip()!r}"
    return None


def pi_models_json(model_cfg: dict, pi_cfg: dict, base_url: str) -> dict:
    m = model_cfg["model"]
    return {
        "providers": {
            pi_cfg["provider"]: {
                "baseUrl": base_url + "/v1",
                "api": pi_cfg["api"],
                "apiKey": "$" + pi_cfg["key_env"],  # env interpolation: key stays out of the file
                "models": [{
                    "id": m["id"],
                    "reasoning": model_cfg["thinking"]["enabled"],
                    "contextWindow": m["context_window"],
                    "maxTokens": m["max_output_tokens"],
                }],
            }
        }
    }


def build_launch(name: str, model_cfg: dict, h: dict, key: str, prompt: str, state_dir: Path,
                 base_url: str) -> tuple[list[str], dict[str, str]]:
    """Return (cmd, env) for one harness run. Shared by smoke.py and run.py.

    state_dir must be a fresh, empty dir: Pi's --agent-dir (gets models.json) or
    Claude Code's CLAUDE_CONFIG_DIR. The key goes only into the returned env.
    """
    env = base_env() | dict(h.get("env", {}))
    values = {
        "prompt": prompt,
        "model": model_cfg["model"]["id"],
        "agent_dir": str(state_dir),
        "effort": model_cfg["thinking"]["effort"],
    }
    if name == "pi":
        (state_dir / "models.json").write_text(json.dumps(pi_models_json(model_cfg, h, base_url), indent=2))
    elif name == "claude":
        env |= {
            "CLAUDE_CONFIG_DIR": str(state_dir),
            "ANTHROPIC_BASE_URL": base_url,
            "ANTHROPIC_MODEL": model_cfg["model"]["id"],
            "ANTHROPIC_DEFAULT_HAIKU_MODEL": model_cfg["model"]["id"],
            "CLAUDE_CODE_MAX_OUTPUT_TOKENS": str(model_cfg["model"]["max_output_tokens"]),
            # Claude Code assumes a 1M window for a model id it doesn't recognize; set the real one
            # so it compacts in time, like Pi (contextWindow in models.json). Checked 2026-12-12.
            "CLAUDE_CODE_MAX_CONTEXT_TOKENS": str(model_cfg["model"]["context_window"]),
        }
    env[h["key_env"]] = key
    return [h["binary"], *fill(h["args"], values)], env


def run_harness(name: str, model_cfg: dict, h: dict, key: str, out_dir: Path, dry: bool,
                capture: bool = False) -> tuple[bool, str]:
    # Workdir lives outside the repo so neither harness discovers this repo's AGENTS.md/CLAUDE.md.
    tmp = Path(tempfile.mkdtemp(prefix=f"bench-smoke-{name}-"))
    workdir, state_dir = tmp / "work", tmp / "state"
    workdir.mkdir()
    state_dir.mkdir()

    base_url = model_cfg["endpoint"]["base_url"].rstrip("/")
    proxy = None
    if capture and not dry:
        proxy = start_capture_proxy(base_url, out_dir / f"{name}.capture.jsonl", key)
        base_url = f"http://127.0.0.1:{proxy.server_address[1]}"
    cmd, env = build_launch(name, model_cfg, h, key, PROMPT, state_dir, base_url)

    try:
        if dry:
            shown_env = {k: ("<key>" if k == h["key_env"] else v) for k, v in env.items()}
            print(f"[dry-run] {name}: cwd={workdir}\n  cmd={cmd}\n  env={shown_env}")
            if name == "pi":
                print(f"  models.json={(state_dir / 'models.json').read_text()}")
            return True, "dry-run"

        if name == "pi":
            extra = sorted(p.name for p in state_dir.iterdir())
            if extra != ["models.json"]:
                return False, f"agent dir not clean before run: {extra}"

        out, err, code, dur = run_child(cmd, env, workdir)
        hide = endpoint_strings(model_cfg["endpoint"]["base_url"])
        out, leaked_out = redact(out, key, hide)
        err, leaked_err = redact(err, key, hide)
        (out_dir / f"{name}.stdout.jsonl").write_text(out)
        (out_dir / f"{name}.stderr.txt").write_text(err)
        if leaked_out or leaked_err:
            print(f"WARNING: {name} output contained the API key; redacted before saving.", file=sys.stderr)

        if code is None:
            return False, f"timeout after {TIMEOUT_S}s"
        if code != 0:
            return False, f"exit code {code} ({dur:.0f}s); see {out_dir.relative_to(ROOT)}/{name}.stderr.txt"
        problem = check_hello(workdir)
        if problem:
            return False, f"{problem} ({dur:.0f}s)"
        if name == "pi":
            leaks = [m for m in PI_LEAK_MARKERS if m in (out + err).lower()]
            if leaks:
                return False, f"personal Pi config may have loaded: {leaks}"
        return True, f"{dur:.0f}s"
    finally:
        if proxy:
            proxy.shutdown()
        shutil.rmtree(tmp, ignore_errors=True)  # removes Pi's temp agent dir and Claude's config dir


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true", help="no key, no network; print commands")
    ap.add_argument("--capture", action="store_true", help="log the request settings each harness sends")
    ap.add_argument("--only", choices=["pi", "claude"], help="run a single harness")
    ap.add_argument("--model-config", type=Path, default=MODEL_CONFIG,
                    help="locked model settings (default: config/model.toml)")
    args = ap.parse_args()

    model_cfg, harnesses = load_config(args.model_config)
    key = "DRY-RUN-NOT-A-KEY" if args.dry_run else read_key(model_cfg["endpoint"]["keychain_service"])

    out_dir = ROOT / "runs/smoke" / time.strftime("%Y%m%d-%H%M%S")
    out_dir.mkdir(parents=True, exist_ok=True)

    ok_all = True
    if not args.dry_run:
        p = probe(model_cfg, key)
        print(f"endpoint  /v1/models={p['models_status']}  alias {model_cfg['model']['id']!r} "
              f"{'found' if p['alias_ok'] else 'MISSING'}  /v1/messages={p['messages_status']}")
        (out_dir / "probe.json").write_text(json.dumps(p, indent=2))
        if not p["alias_ok"]:
            ok_all = False

    names = [args.only] if args.only else ["pi", "claude"]
    for name in names:
        ok, detail = run_harness(name, model_cfg, harnesses[name], key, out_dir, args.dry_run, args.capture)
        ok_all &= ok
        print(f"{name:<7} {'PASS' if ok else 'FAIL'}  {detail}")

    if args.capture and not args.dry_run:
        summarize_capture({n: out_dir / f"{n}.capture.jsonl" for n in names})
    print(f"transcripts: {out_dir.relative_to(ROOT)}")
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main())
