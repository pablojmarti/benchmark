# Phase 6 handoff: Compare Qwen4 with Qwen3.6

Date: 2026-12-16
Status: done. All 45 Qwen4 runs have a result. `REPORT.md` recommends Qwen4, with limits.

## Verify

```
uv run runner/run.py --check results/qwen4.jsonl --harnesses pi --model-config config/model-qwen4.toml && uv run runner/compare_models.py
```

Output when this handoff was written:

```
qwen4.jsonl: 45 rows, 45 expected, 45 transcripts checked
audit: 17 warning(s) (not failures; read the transcript to judge)
OK
wrote report/models/qwen3.6-35b-a3b-4bit-vs-qwen4-35b-a3b-mlx-4bit.md
```

It needs `results/`, which exists only on the benchmark machine. The 17 warnings are the model's own scratch files in `/tmp`, not the setup.

## What was built

- `config/model-qwen4.toml` and `--model-config` (PR #37): run the benchmark with another model.
- `runner/compare_models.py`: compares two results files and writes one report per comparison into `report/models/`.
- `REPORT.md`, section "Which model": the result and its limits.
- Local only: `results/qwen4.jsonl` (45 runs), `results/qwen4.log`, `results/qwen4-trial.jsonl` (3-run trial).

## Result

| | Qwen3.6 | Qwen4 |
|---|---|---|
| Passed | 30/45 | 38/45 |
| Ended normally but wrong | 10 of 40 | 4 of 42 |
| Median time per run | 47 s | 94 s |

Both gaps have p ≈ 0.08, so they could still be chance. Counted per task, the pass-rate evidence is weaker (p ≈ 0.19).

## Decisions made

- Pi only. The baseline is Pi's 45 Qwen3.6 rows in `results/full-regraded.jsonl`, not rerun.
- Qwen4 ran at its recommended temperature, 1.0. The output cap stayed at 32,768.
- The run was paused after 15 runs (work VPN) and resumed the same day. No finished run was redone. The run that was interrupted had no result and started again from scratch.

## Known issues

- **Conditions aren't fully equal.** oMLX's 4-bit KV-cache compression (`turboquant_kv_enabled`) was on for Qwen3.6 and off for Qwen4. Multi-token prediction (`mtp_enabled`) was off for Qwen3.6 and on for Qwen4. Both ran on oMLX 0.8.5.
- **The Qwen4 server snapshot was taken after the run** (`config/server-snapshot-model-qwen4.json`). Its `:bench` profile matches all locked values and was last changed before the trial. The snapshot has no change date for the other server settings, such as compression and MTP.
- **from-scratch-hard attempt 1 stopped in the middle of its thinking,** and Pi accepted it as finished. It matches oMLX #6141. It counts as a FAIL.
- **Both timeouts (write-tests-hard 2, write-tests-medium 3) are the model's own check script hanging.** The hidden tests pass on the saved work, but a timeout never counts as a pass.
- **Qwen4 skipped thinking in 319 of 668 calls.** Phase 7 tests a possible fix.
- from-scratch-medium attempt 2 installed npm's `semver` in `/tmp` to check its own code. The prompt doesn't forbid it, and attempts 1 and 3 passed without it.
- The server answers even for model names that don't exist, so only the alias check in `run.py` proves which model is used.

## Testing another model later

Follow `TESTING-MODELS.md`. The runner now also clears the scratch files a run leaves in `/tmp`. The Qwen3.6 and Qwen4 runs didn't have that cleanup.

## Next phase starts with

Phase 7 (`PLAN-PI-SETUPS.md`), only when the user says so. If the user accepts Qwen4 as the winner, follow the "If Qwen4 wins" order.
