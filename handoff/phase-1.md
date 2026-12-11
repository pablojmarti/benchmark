# Phase 1 handoff: Connect every harness to the same model

Date: 2026-12-10
Status: done. Both harnesses pass the smoke test unattended, and the endpoint probe passes.

## Verify

```
uv run runner/smoke.py
```

The user must run this, because it reads the Keychain. Agents can run `uv run runner/smoke.py --dry-run` (no key, no network).

Output of the last real run (2026-12-10 17:42):

```
endpoint  /v1/models=200  alias 'Qwen3.6-35B-A3B-4bit:bench' found  /v1/messages=200
pi      PASS  3s
claude  PASS  7s
```

## What was built

- `pyproject.toml`: uv project with no dependencies yet. Python >= 3.11, for tomllib.
- `config/model.toml`: locked model and sampling settings. The server alias `Qwen3.6-35B-A3B-4bit:bench` must enforce them.
- `config/harnesses.toml`: binary paths, CLI flags and env per harness. No secrets.
- `runner/smoke.py`: probes the endpoint (`/v1/models`, whether the alias exists, `/v1/messages`), then runs each harness on a hello-world prompt in a temp workdir with a 300 s hard timeout. Transcripts are redacted and saved to `runs/smoke/<ts>/`.

- `runner/server_info.py`: reads the oMLX version, load, base model and profile settings into `config/server-snapshot.json`, and checks the `:bench` profile against `config/model.toml`. The user runs it, because it needs the key; if the admin API refuses the benchmark key, it asks for the oMLX main key.
- `config/create-bench-profile.sh`: creates the `:bench` profile through the oMLX admin API.

## How to use it

- `uv run runner/smoke.py`: real run, both harnesses.
- `uv run runner/smoke.py --only pi` or `--only claude`: one harness.
- `uv run runner/smoke.py --dry-run`: print the commands and env, with the key masked.
- `uv run runner/server_info.py`: server snapshot and settings check (Phase 3 should record `omlx_version` per run).

## Decisions made

See NOTES.local.md, 2026-12-10 "Phase 1 setup decisions": server alias for sampling, thinking on, Pi on openai-completions, a fresh Claude config dir per run, workdirs in $TMPDIR.

## Known issues and open questions

- The server profile is created with `config/create-bench-profile.sh` (oMLX admin API). Both harnesses used it.
- RESOLVED: Claude Code works with `/v1/messages` directly, so no LiteLLM. Pi works with `apiKey: "$LOCAL_LLM_API_KEY"`.
- SETTLED 2026-12-10 (capture `runs/smoke/20261210-185514`): both harnesses send model `:bench`, effort `high` and max tokens 32768, and neither sends temperature/top_p/top_k. Recheck with `uv run runner/smoke.py --capture` after any harness upgrade. Remaining unknown, which doesn't block anything: whether oMLX maps Anthropic `output_config.effort` the same way as OpenAI `reasoning_effort`.
- DONE: `config/server-snapshot.json` saved (oMLX 0.8.5). It shows `force_sampling: false`, so client-sent sampling values can override `:bench`. See NOTES.local.md, "Server snapshot and oMLX override behaviour".
- Phase 3: Claude Code's token usage via this server is odd (see NOTES.local.md, "First real smoke test").
- The Pi leak check is a heuristic (it looks for "gondolin", "herdr" or ".pi/agent" in the output, and checks the agent dir holds only models.json before the run).
- The Pi version is not yet recorded in the output. Phase 3's results file must include it.

## Next phase starts with

Phase 2 (task suite), once the user agrees. First action: write `runner/validate_tasks.py` and one easy bug-fix task, and check that its hidden tests fail on `repo/` and pass on `reference/`.
