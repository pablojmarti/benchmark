"""Snapshot the oMLX server: version, load, base model settings and the :bench profile.

Usage:
    uv run runner/server_info.py            # reads the key from the Keychain; run it yourself
    uv run runner/server_info.py --dry-run  # no key: only checks the endpoint answers

Writes config/server-snapshot.json, or server-snapshot-<config name>.json for another
--model-config (no secrets), and checks the :bench profile
against config/model.toml. Exits 0 only if every locked value matches.

The admin API may need the oMLX *main* key rather than the benchmark key. If the
Keychain key is refused there, the script asks for the main key (hidden input).
"""

from __future__ import annotations

import argparse
import getpass
import json
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from benchconfig import MODEL_CONFIG, load_model_config

ROOT = Path(__file__).resolve().parent.parent
UA = "bench-runner/0.1"  # Cloudflare returns 403 for the default Python-urllib UA


def get(url: str, key: str | None) -> tuple[int, object]:
    req = urllib.request.Request(url, headers={"user-agent": UA})
    if key:
        req.add_header("authorization", f"Bearer {key}")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            body = r.read().decode(errors="replace")
            status = r.status
    except urllib.error.HTTPError as e:
        return e.code, None
    except Exception as e:
        return 0, type(e).__name__
    try:
        return status, json.loads(body)
    except json.JSONDecodeError:
        return status, None


def keychain_key(service: str) -> str:
    out = subprocess.run(["security", "find-generic-password", "-s", service, "-w"],
                         capture_output=True, text=True)
    if out.returncode != 0 or not out.stdout.strip():
        sys.exit(f"FAIL: no Keychain item for service '{service}'.")
    return out.stdout.strip()


def expected_settings(model_cfg: dict) -> dict:
    s = model_cfg["sampling"]
    return {
        "temperature": s["temperature"],
        "top_p": s["top_p"],
        "top_k": s["top_k"],
        "min_p": s["min_p"],
        "presence_penalty": s["presence_penalty"],
        "max_tokens": model_cfg["model"]["max_output_tokens"],
        "thinking_budget_enabled": False,  # thinking on, no budget
    }


def snapshot_path(model_config: Path) -> Path:
    suffix = "" if model_config.resolve() == MODEL_CONFIG else f"-{model_config.stem}"
    return ROOT / f"config/server-snapshot{suffix}.json"


def profile_body(model_cfg: dict) -> dict:
    """The oMLX profile that config/create-bench-profile.sh creates."""
    name = model_cfg["model"]["id"].split(":", 1)[1]
    return {"name": name, "display_name": name, "api_name": name, "expose_as_model": True,
            "settings": expected_settings(model_cfg)}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--model-config", type=Path, default=MODEL_CONFIG,
                    help="locked model settings (default: config/model.toml)")
    ap.add_argument("--print-profile", action="store_true",
                    help="no key, no network: print the profile URL and JSON body")
    args = ap.parse_args()

    OUT = snapshot_path(args.model_config)
    model_cfg = load_model_config(args.model_config)
    base = model_cfg["endpoint"]["base_url"].rstrip("/")
    base_model = model_cfg["model"]["base_model"]
    profile_name = model_cfg["model"]["id"].split(":", 1)[1]

    if args.print_profile:
        print(f"{base}/admin/api/models/{urllib.parse.quote(base_model, safe='')}/profiles")
        print(json.dumps(profile_body(model_cfg)))
        return 0

    if args.dry_run:
        code, _ = get(f"{base}/api/status", None)
        print(f"dry-run: /api/status without key -> HTTP {code} (401/403 expected, 0 means unreachable)")
        return 0

    key = keychain_key(model_cfg["endpoint"]["keychain_service"])

    status_code, status = get(f"{base}/api/status", key)
    models_path = f"{base}/admin/api/models"
    code, models = get(models_path, key)
    if code in (401, 403) and sys.stdin.isatty():
        print(f"admin API refused the benchmark key (HTTP {code}).")
        key = getpass.getpass("oMLX main API key (not shown): ").strip()
        status_code, status = get(f"{base}/api/status", key)
        code, models = get(models_path, key)
    if code != 200:
        print(f"FAIL: {models_path} -> HTTP {code}")
        if code in (401, 403) and not sys.stdin.isatty():
            print("The admin API needs the oMLX main key. Run this in your own terminal so it can ask for it.")
        return 1

    m_list = models.get("models", models) if isinstance(models, dict) else models
    model = next((m for m in m_list if m.get("id") == base_model), None)
    code, profiles = get(f"{base}/admin/api/models/{urllib.parse.quote(base_model, safe='')}/profiles", key)
    prof_list = (profiles or {}).get("profiles", []) if code == 200 else []
    bench = next((p for p in prof_list if p.get("name") == profile_name), None)

    snapshot = {
        "taken_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "omlx_version": (status or {}).get("version") if isinstance(status, dict) else None,
        "status": status if isinstance(status, dict) else {"http": status_code},
        "base_model": model,
        "profiles": {p.get("name"): {"exposed": p.get("expose_as_model"), "settings": p.get("settings")}
                     for p in prof_list},
    }
    text = json.dumps(snapshot, indent=2, sort_keys=True)
    if key in text:
        sys.exit("FAIL: the API key appeared in the server reply; snapshot not written.")
    OUT.write_text(text + "\n")
    del key

    st = snapshot["status"]
    print(f"oMLX {snapshot['omlx_version']}  running={st.get('active_requests', '?')} waiting={st.get('waiting_requests', '?')}")
    print(f"base model {base_model}: {'found' if model else 'MISSING'}")
    if not bench:
        print(f"FAIL: profile {base_model}:{profile_name} not found. Run config/create-bench-profile.sh.")
        return 1

    got = bench.get("settings") or {}
    ok = True
    for k, want in expected_settings(model_cfg).items():
        have = got.get(k)
        match = have == want
        ok &= match
        print(f"  {'ok  ' if match else 'DIFF'} {k:<24} server={have!r:<8} config={want!r}")
    extra = sorted(set(got) - set(expected_settings(model_cfg)))
    if extra:
        print(f"  other profile settings: {', '.join(f'{k}={got[k]!r}' for k in extra)}")
    print(f"snapshot: {OUT.relative_to(ROOT)}")
    print(f"PASS: :bench matches {args.model_config.name}" if ok else f"FAIL: :bench differs from {args.model_config.name}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
