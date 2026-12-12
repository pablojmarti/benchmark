# Phase 3 handoff: Runner and trial run

Date: 2026-12-12
Status: done. `runner/run.py` runs harness × task × attempt unattended and wrote `results/trial.jsonl` (6/6 runs ok and passed).

## Verify

The verify in `PLAN.md` is a real run: it reads the key from the Keychain, so **the user** runs it, not an agent:

```
uv run runner/run.py --tasks bug-fix-easy refactor-medium write-tests-hard --attempts 1 --out results/trial.jsonl
```

The user ran it on 2026-12-12. A fresh agent can check its output without the key or the network:

```
uv run pytest -q
uv run runner/run.py --check results/trial.jsonl --tasks bug-fix-easy refactor-medium write-tests-hard --attempts 1
```

Output when this handoff was written:

```
38 passed
trial.jsonl: 6 rows, 6 expected, 6 transcripts checked
OK
```

`results/` is gitignored (local only), so `--check` works only on the benchmark machine.

## What was built

- `runner/run.py`: the runner. For each run it:
  - copies `repo/` into a fresh `$TMPDIR` workdir, outside the repo
  - starts the harness from a fresh state dir, with `prompt.md` as the prompt
  - enforces the time limit from `task.toml`. On timeout it sends SIGTERM to the process group, then SIGKILL after 10 s.
  - grades with `run_hidden_tests()` and appends one JSONL row

  Other features:
  - Resumes by skipping rows already in `--out`.
  - `--dry-run` shows what would run, with no key and no network.
  - `--check` verifies a results file.
- `runner/smoke.py`: `build_launch()` (cmd + env per harness) is shared with `run.py`. Claude Code now gets `CLAUDE_CODE_MAX_CONTEXT_TOKENS`.
- `runner/tests/test_run.py`, `runner/tests/test_smoke.py`, `runner/tests/fixtures/`: 26 tests with a fake harness and trimmed real transcripts. No key, no network.
- `.gitignore`: `results/` and `config/key-fingerprint.json`.

Per run, the runner writes:

- one row in `--out` (fields from `AGENTS.md` plus `harness_version`, `exit_code`, `time_limit_s`, `started_at`)
- `results/transcripts/<out name>/<harness>-<task>-<attempt>.jsonl`: compact, redacted transcript. `transcript_path` points here.
- `runs/<batch>/<harness>-<task>-<attempt>/`: full redacted transcript, `stderr.txt`, `grade.txt` and the final `workdir/`, for failure analysis (scratch)

## Trial results

| harness | task | result | time | tokens in / out | tool calls |
|---|---|---|---|---|---|
| pi 1.8.0 | bug-fix-easy | PASS 41/41 | 12 s | 17,105 / 1,037 | 6 |
| claude 2.1.345 | bug-fix-easy | PASS 41/41 | 14 s | 77,130 / 830 | 6 |
| pi | refactor-medium | PASS 18/18 | 33 s | 34,322 / 3,288 | 15 |
| claude | refactor-medium | PASS 18/18 | 67 s | 255,397 / 5,746 | 26 |
| pi | write-tests-hard | PASS 8/8 | 100 s | 110,587 / 10,437 | 12 |
| claude | write-tests-hard | PASS 8/8 | 140 s | 430,573 / 12,516 | 19 |

**Measured time per run:** 12–140 s of harness time, 61 s on average. Grading and copying add about 1 s per run. The 6 runs took 6 min 10 s wall clock.

**Expected Phase 4 total** (90 runs):
- About 1.5 h if the remaining tasks behave like the trial.
- Plan for 2–4 h, because 9 of the 15 tasks are medium or hard and haven't been tried yet.
- Worst case, if every run times out: 3 × 2 × (5×600 + 5×1200 + 5×1800) s = 30 h.

## `null` fields per harness

- **Trial:** no field came out `null` for either harness.
- **Claude Code, timed out:** `tokens_in` and `tokens_out` are `null`, because Claude Code reports usage only in its final `result` event. `tool_calls` is still counted.
- **Pi, timed out:** tokens and tool calls count the requests that finished.
- **Harness never started** (crash on launch, empty transcript): `tokens_in`, `tokens_out` and `tool_calls` are all `null`.

How each metric is defined:
- `tokens_in` counts every input token, cached or not.
- `tokens_out` includes thinking.

## How to use it

The Phase 4 command. The user runs it in their own terminal (Keychain), with the machine kept awake:

```
caffeinate -i uv run runner/run.py --attempts 3 --out results/full.jsonl >> results/full.log 2>&1 &
tail -f results/full.log
```

- **Resume:** if it stops, run the same command again. Finished rows are skipped.
- **Check:** `uv run runner/run.py --check results/full.jsonl` (all 15 tasks, both harnesses, 3 attempts by default).
- **Preview:** `uv run runner/run.py --dry-run --attempts 3 --out results/full.jsonl` lists the 90 runs.

## Decisions made

The reasoning for each is in `NOTES.local.md`, entries dated 2026-12-11 and 2026-12-12.

- **A timeout never passes.** `passed` = all hidden tests pass and `status != timeout`. Timed-out runs are still graded, so `tests_passed` shows how far they got.
- **`status` values:** `ok`, `timeout`, or `crash` (non-zero exit, or the harness couldn't start).
- **Run order:** attempt → task → harness, so both harnesses see the endpoint at about the same time.
- **Redaction:** before anything is saved, the runner replaces the key (`<REDACTED>`), the endpoint URL and hostname (`<ENDPOINT>`), home-dir paths (`/Users/<USER>`) and the bare login name (`<USER>`). It applies this to transcripts, stderr, grader output, the saved workdir and results rows. Raw harness output stays in the temp dir outside the repo. The login name was added after it leaked through `ls -l` output in the trial.
- **Compact transcripts** drop streaming deltas and repeated messages (Pi `message_update`, `message_start`, the messages inside `turn_end`/`agent_end`; Claude Code `thinking_tokens`). Metrics are the same as from the full transcript.
- **Key check without the key:** a real run writes the key's length and SHA-256, never the key, to `config/key-fingerprint.json` (gitignored). `--check` uses it to find the key.
- **`results/` is local only** (gitignored). Only code, handoffs, `REPORT.md` and `report/` charts get committed. `PLAN.md` and `AGENTS.md` are updated.
- **Context window:** Claude Code assumed a 1M-token window for our unrecognized model id. It now gets `CLAUDE_CODE_MAX_CONTEXT_TOKENS` = `context_window` from `config/model.toml` (128000), the same value Pi gets. Checked against a local fake API server.
- **Claude Code auto-update stays on.** The user updates by hand and pauses updates during Phase 4. `harness_version` records the version per run.
- **No sandbox, and Claude Code keeps `--dangerously-skip-permissions`** (set in Phase 1, confirmed by the user on 2026-12-12). `claude -p` would otherwise block tool calls with no one to approve them. Stock Pi has no permission system, so this gives both harnesses the same freedom. Accepted risk: both run as the user, unsandboxed.
- **Tasks stay as they are for Phase 4,** even though the trial was 6/6. Harder tasks only afterwards, if needed (user).

## Known issues and open questions

- **The trial passed 6 out of 6.** Phase 4 may not separate the harnesses on pass rate. Speed and tokens already differ (Claude Code used 2–7× the input tokens and took 1.1–2× as long). The user decided to run the current tasks first.
- **Pause Claude Code updates before starting Phase 4** (user). The trial ran on 2.1.345.
- **Effort mapping is still unchecked** from Phase 1: it isn't confirmed that oMLX treats OpenAI `reasoning_effort` and Anthropic `output_config.effort` the same way. Check it first if results look skewed.
- **Claude Code timeouts have `null` tokens** (see above). Phase 5 should report token comparisons over runs where both harnesses have values, or say how `null` rows were handled.
- **Each harness keeps its own compaction behaviour** near the 128k window. Both now know the real window. Long runs on hard tasks are where differences would show.

## Next phase starts with

Phase 4, once the user agrees. First action: the user pauses Claude Code updates and starts the Phase 4 command above in their own terminal. The agent then checks `results/full.log` now and then, and runs `--check` when it finishes.
