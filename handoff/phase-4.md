# Phase 4 handoff: Full run

Date: 2026-12-13
Status: done. `results/full.jsonl` has all 90 runs (15 tasks × 2 harnesses × 3 attempts), including timeouts and crashes. These come from the **second** full run. The first run was set aside because of two setup bugs (see "Runs redone").

## Verify

```
uv run runner/run.py --check results/full.jsonl
```

Output when this handoff was written:

```
full.jsonl: 90 rows, 90 expected, 90 transcripts checked
audit: 18 warning(s) (not failures; read the transcript to judge)
  ! ... (18 lines, all "used /tmp file it didn't create", see below)
OK
```

`results/` is gitignored (local only), so `--check` works only on the benchmark machine. `uv run pytest -q` runs 46 tests with no key and no network.

## What was built

- `runner/run.py` (PR #28):
  - **Workdir:** fixed and short, `/tmp/hrun/project`. It is wiped before and after each run, together with Claude Code's per-cwd temp dir `/private/tmp/claude-<uid>/<cwd slug>`.
  - **Repo block:** each harness runs under `sandbox-exec`. Reading or writing under the benchmark repo is denied, and nothing else is.
  - **Lock file:** `/tmp/hrun.lock` keeps a second runner from starting.
  - **Audit:** `--check` prints audit warnings that don't fail the check. It flags write/edit calls outside the workdir, `/tmp` paths a run used before creating them, and any mention of the repo path.
- `runner/tests/test_run.py`: tests for all of the above (46 tests total).
- `PLAN.md`: Defaults now cover the workdir and the repo block. Phase 4 records the rerun.

Local only (gitignored), on the benchmark machine:

- `results/full.jsonl`, `results/full.log`, `results/transcripts/full/`: the run that counts.
- `runs/20261212-181537/`: full transcripts, `stderr.txt`, `grade.txt` and the final workdir per run (scratch, but needed for the Phase 5 failure analysis).
- `results/full-run1.*`, `results/transcripts/full-run1/`, `runs/20261212-091036/`: the first run, kept for reference only. `--check` passes on it too, with 511 warnings, which are expected because of its old random workdir path.
- `results/trial2.jsonl`: the 6-run trial that gated the rerun.

## Results at a glance

| | Pi 1.8.0 | Claude Code 2.1.345 |
|---|---|---|
| Passed | 28/45 | 25/45 |
| Status | 45 ok | 41 ok, 3 timeout, 1 crash |
| Median time per run | 47 s | 87 s |
| Harness time, all runs | 1.4 h | 3.7 h |

| task | Pi | Claude Code |
|---|---|---|
| add-feature-easy | 2/3 | 1/3 |
| add-feature-medium | 0/3 | 0/3 |
| add-feature-hard | 0/3 | 0/3 |
| bug-fix-easy | 3/3 | 3/3 |
| bug-fix-medium | 3/3 | 3/3 |
| bug-fix-hard | 3/3 | 2/3 |
| from-scratch-easy | 2/3 | 0/3 |
| from-scratch-medium | 0/3 | 1/3 |
| from-scratch-hard | 0/3 | 0/3 |
| refactor-easy | 3/3 | 3/3 |
| refactor-medium | 3/3 | 2/3 |
| refactor-hard | 3/3 | 3/3 |
| write-tests-easy | 3/3 | 3/3 |
| write-tests-medium | 0/3 | 2/3 |
| write-tests-hard | 3/3 | 2/3 |

The rerun took 5 h 06 min of wall-clock time (2026-12-12, 18:15–23:21), in one go with no restarts. Harness versions were the same for all 90 runs.

## How to use it

- Check: `uv run runner/run.py --check results/full.jsonl`
- To read one run, start with `runs/20261212-181537/<harness>-<task>-<attempt>/grade.txt` for which tests failed, then `transcript.jsonl`.
- Phase 5 rebuilds charts from `results/full.jsonl` with `runner/report.py` (to be written).

## Runs redone, and why

The first full run (2026-12-12, 09:10–15:32) was thrown out and all 90 runs were redone (user decision). Only redoing all of them is fair: redoing just the affected runs would give those runs a second chance.

1. **Wrong-path writes.** The workdir was a long random `$TMPDIR` path. The model often copied it wrong (dropping `/work` or part of the name), and both harnesses' write tools create missing folders. Files ended up outside the graded workdir. That caused 7 of run 1's 40 failures: 5 Pi, 2 Claude Code.
2. **Hidden tests read.** After a wrong-path read, Pi on `write-tests-hard` attempt 1 ran `find / -name slots.py`, found this repo, and read the hidden tests and mutants. Its PASS was contaminated.

Fixes are in PR #28. A 6-run trial (`results/trial2.jsonl`) was clean before the rerun started. In the rerun, the audit shows no writes outside the workdir and no mention of the repo path.

## Anomalies in the run that counts

All of these are recorded as they happened, with nothing retried. Details are in `NOTES.local.md`, entries dated 2026-12-12.

- **Output-token cap, 5 runs.** The model writes the whole program inside its thinking and runs out of the 32,768 output tokens before making a tool call.
  - Pi stops with stopReason `length`: from-scratch-hard attempts 1 and 2, from-scratch-medium attempts 1 and 3. Each scores 0 tests, takes about 272 s and makes 0 tool calls.
  - Claude Code retries, then exits 1, so status is `crash`: from-scratch-hard attempt 3, with 131,072 tokens out.
  - Each harness reacts to the cap in its own stock way, and that is part of the result.
- **Finished but hung, 1 run:** Claude Code from-scratch-easy attempt 2.
  - Claude Code reported success at 338 s with 24/24 correct code. A long Bash command it had moved to the background kept `claude -p` alive until the 600 s kill.
  - Under the rule "a timeout never passes" it is a FAIL.
  - Run 1 had the same pattern once.
- **Real timeouts, 2 runs:** Claude Code from-scratch-hard attempt 2 (58/67) and from-scratch-medium attempt 3 (122/126). Both have `tokens_in`/`tokens_out` = `null`, because Claude Code reports usage only at the end.
- **Grader timeout shows as `0/0 tests`, 1 run:** Claude Code add-feature-easy attempt 2 (status `ok`).
  - The hidden tests hung on its code, hit the grader's 120 s limit, and no report was written.
  - `passed = false` is correct, because one test had already failed. `tests_passed`/`tests_total` should be read as **unknown**, not 0/0.
  - The user chose to document this rather than change the runner. Phase 5 must treat `tests_total == 0` as "grader timed out".
- **`/tmp` carry-over between runs:** the 18 audit warnings.
  - Most are false positives: the program under test created the file, or the file was deliberately missing, like `/tmp/nonexistent.csv`.
  - One real case: Claude Code add-feature-medium attempt 3 ran its manual test on `/tmp/test2.json`, which Pi had created one run earlier.
  - This only affects the model's own manual checks, not grading.

## `null` fields per harness

- **Pi:** none.
- **Claude Code:** `tokens_in` and `tokens_out` are `null` for the 2 real timeouts. The "finished but hung" run has tokens, because its result event arrived before the kill.

## Decisions made

- Option A after run 1: fix the runner and redo all 90 runs (user, 2026-12-12).
- The harness workdir is `/tmp/hrun/project`, fixed and wiped before and after each run.
- `sandbox-exec` blocks harness reads and writes under the repo only (user, 2026-12-12). The earlier decision of no general sandbox still stands.
- `0/0 tests` rows stay as they are and are documented, with no runner change (option B, user).
- `/tmp` leftovers: audit warning only, nothing deleted (option b, user).
- Audit warnings never fail `--check`. Why: a blocked `find /` prints the repo path, and a wrong-path write is a real model failure. Both are worth reading, not reasons to reject a results file.

## Known issues and open questions

- **Phase 5 must handle:** `tests_total == 0` (grader timeout), `null` tokens on Claude Code timeouts, and the "finished but hung" run. For that run, report the time from Claude Code's result event alongside the official FAIL.
- **Output cap:** 5 runs failed on it. Whether 32,768 is too low for this model with thinking set to `high` is a question for the user before any future rerun. Changing it would mean redoing all runs.
- **Three tasks had 0 passes on both harnesses:** add-feature-medium, add-feature-hard and from-scratch-hard. Phase 5 should check in `grade.txt` whether the same hidden tests fail every time (a possible task problem) or different ones (model weakness). The blind solves in Phase 2 passed 15/15, so the prompts are complete for a strong model.
- **write-tests-medium:** Pi 0/3 against Claude Code 2/3. The Phase 2 notes warn about a float-fragile `wait_time` test, so Phase 5 should check whether that's the cause.
- **Still unchecked from Phase 1:** whether oMLX maps OpenAI `reasoning_effort` and Anthropic `output_config.effort` the same way.
- **For any future rerun:** clear the `/tmp` scratch names the models reuse (`/tmp/test*.json`, `/tmp/test*.csv`), or wipe `/tmp` entries created during each run.

## Next phase starts with

Phase 5, in a new session, once the user agrees. First action: read this handoff and `NOTES.local.md`, then write `runner/report.py` to load `results/full.jsonl` with the caveats above.
