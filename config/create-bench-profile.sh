#!/bin/sh
# Usage: sh config/create-bench-profile.sh [config/model-qwen4.toml]
#   Run it yourself, from the repo root, in your own terminal. Default config: config/model.toml
# Creates the oMLX profile <base_model>:bench with the locked values from that config file.
# Asks for the oMLX main API key; it goes to curl on stdin, never on a command line or in a file.
CFG=${1:-config/model.toml}
OUT=$(uv run runner/server_info.py --model-config "$CFG" --print-profile) || exit 1
URL=$(printf '%s\n' "$OUT" | sed -n 1p)
BODY=$(printf '%s\n' "$OUT" | sed -n 2p)
echo "Profile to create: $BODY"
printf 'oMLX main API key (not shown): '; stty -echo; IFS= read -r KEY; stty echo; echo
auth() { printf 'header = "Authorization: Bearer %s"\n' "$KEY"; }
auth | curl -sS -K - -X POST -H 'Content-Type: application/json' --data-binary "$BODY" "$URL"; echo
auth | curl -sS -K - "$URL" | python3 -I -c '
import json, sys
for p in json.load(sys.stdin).get("profiles", []):
    if p.get("name") == "bench":
        print(p.get("name"), "exposed=%s" % p.get("expose_as_model"), json.dumps(p.get("settings"), sort_keys=True))'
unset KEY
