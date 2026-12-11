#!/bin/sh
# Usage: sh config/create-bench-profile.sh   (run it yourself, from the repo root, in your own terminal)
# Creates the oMLX profile Qwen3.6-35B-A3B-4bit:bench with the locked values from
# config/model.toml (same values as :judge on 2026-12-08, frozen here so :judge can change freely).
# Asks for the oMLX main API key; it goes to curl on stdin, never on a command line or in a file.
B=$(uv run python -c "import sys; sys.path.insert(0, 'runner'); from benchconfig import load_model_config as l; print(l()['endpoint']['base_url'])") || exit 1
M=Qwen3.6-35B-A3B-4bit
BODY='{"name":"bench","display_name":"bench","api_name":"bench","expose_as_model":true,
"settings":{"max_tokens":32768,"temperature":0.6,"top_p":0.95,"top_k":20,"min_p":0.0,
"presence_penalty":0.0,"thinking_budget_enabled":false}}'
printf 'oMLX main API key (not shown): '; stty -echo; IFS= read -r KEY; stty echo; echo
auth() { printf 'header = "Authorization: Bearer %s"\n' "$KEY"; }
auth | curl -sS -K - -X POST -H 'Content-Type: application/json' --data-binary "$BODY" "$B/admin/api/models/$M/profiles"; echo
auth | curl -sS -K - "$B/admin/api/models/$M/profiles" | python3 -I -c '
import json, sys
for p in json.load(sys.stdin).get("profiles", []):
    if p.get("name") in ("judge", "bench"):
        print(p.get("name"), "exposed=%s" % p.get("expose_as_model"), json.dumps(p.get("settings"), sort_keys=True))'
unset KEY
