# Which harness for my local model: Pi or Claude Code?

**Use Pi.** With Qwen3.6-35B-A3B-4bit it is clearly faster, uses far fewer tokens, and every one of its runs ended by itself. It also passed more runs (30 vs 25 of 45), but that gap is too small to prove that Pi gets better code out of the model.

**Use Qwen4-35B-A3B as the model in Pi.** It passed 38 of 45 runs, against 30 for Qwen3.6. That is promising but not proven, and it is slower. See [Which model](#which-model-qwen4-or-qwen36).

Everything up to that section is about the harness and was measured with Qwen3.6.

Setup: 15 Python tasks × 3 attempts × 2 harnesses = 90 unattended runs, 2026-12-12. Both harnesses used the same model, sampling settings, prompts and time limits. Pi 1.8.0 ran stock, without my extensions. Claude Code was 2.1.345. All tables: [`report/summary.md`](report/summary.md).

## Results

| | Pi | Claude Code |
|---|---|---|
| Runs passed | **30/45 (67%)** | 25/45 (56%) |
| Median time per run | **47 s** | 87 s |
| Harness time, all 45 runs | **1.4 h** | 3.7 h |
| Harness time per passed run | **2.8 min** | 8.8 min |
| Median input tokens per run (cached included) | **38k** | 246k |
| Runs that timed out or crashed | **0** | 4 |

- **Speed is the solid result.** Pi was faster in 42 of the 45 task-and-attempt pairs. Where both passed, Claude Code typically took 1.5 times as long and processed 4 times the input tokens.
- **The pass-rate gap could be chance** (Fisher's exact test, p ≈ 0.39). Pi did better on 6 tasks, Claude Code on 2, and 7 were tied.

![Pass rate by task category](report/pass_rate_by_category.png)

![Time per run](report/time_by_task.png)

## By type of work

- **Bug fixes and refactors:** safe with either harness. Pi 18/18, Claude Code 16/18.
- **Adding features:** weak. Pi 4/9, Claude Code 1/9.
- **Small projects from scratch:** poor with both. Pi 2/9, Claude Code 1/9.
- **Writing tests:** about equal. Pi 6/9, Claude Code 7/9.

## Why runs failed

![Why runs failed](report/failure_causes.png)

- **Wrong code, reported as finished (Pi 7, Claude Code 12).** This is the most common failure. The model says it is done, but missed something the prompt asks for. All 6 add-feature-medium runs left out `"due": null`, for example.
- **Output cap (Pi 5, Claude Code 1).** The model spent all 32,768 output tokens on one reply, mostly thinking. All 6 were from-scratch tasks. This is Pi's main weakness here.
- **Runs that did not end cleanly (Claude Code only).** Two ran out of time, one finished but was kept alive by a background command, and one stopped mid-task after polling a subagent.
- **Bad tool calls were rare:** 2.3% of Pi's calls and 1.1% of Claude Code's were rejected.

Hidden tests that failed in every failed run of a task were checked against the prompt. One task had faulty tests (see below). The others ask only for what the prompt states.

## How to use this

1. Use Pi for bug fixes, refactors and small, well-specified changes.
2. Check the result against the request yourself. "All tests pass" from this model is not evidence.
3. Don't hand this model a whole project in one prompt. Split it into smaller steps.

## Limits

- **One task was regraded after the results were in.** Two add-feature-hard tests rejected a valid way of saving data safely. I fixed them and graded all 6 saved results again, for both harnesses. Pi went from 28 to 30 passes and Claude Code stayed at 25. The recommendation is the same either way.
- **One model, 15 small Python tasks, 3 attempts each.** Another model or a large codebase could give a different answer.
- **Stock Pi was tested,** not my daily setup with extensions and the Gondolin sandbox.
- **Both harnesses asked for `high` thinking effort,** but whether the server treats the two request formats the same was never confirmed.
- **Pi always ran first in each pair,** and some scratch files in `/tmp` carried over between runs. They only touched the model's own manual checks, not grading.

## Which model: Qwen4 or Qwen3.6?

**Use Qwen4, and allow for longer runs.** Added 2026-12-16. Same 15 tasks × 3 attempts, on stock Pi 1.8.0 only. All tables: [full comparison](report/models/qwen3.6-35b-a3b-4bit-vs-qwen4-35b-a3b-mlx-4bit.md).

| | Qwen3.6-35B-A3B | Qwen4-35B-A3B |
|---|---|---|
| Runs passed | 30/45 (67%) | **38/45 (84%)** |
| Runs that ended normally but were wrong | 10 of 40 | **4 of 42** |
| Runs ended by the output cap | 5 | **0** |
| Runs that timed out | **0** | 2 |
| Median time per run | **47 s** | 94 s |
| Median output tokens per run | **5.1k** | 9.3k |

- **The pass-rate gap could still be chance** (Fisher's exact test, p ≈ 0.08). The same goes for wrong results (p ≈ 0.08).
- **The gain comes from a few tasks.** Qwen4 did better on 4 tasks, Qwen3.6 on 1, and 10 were tied. Three tasks that Qwen3.6 never solved account for all 8 extra passes: add-feature-medium (3/3), from-scratch-medium (3/3) and write-tests-medium (2/3). The other two differences cancel out. Counted per task, the evidence is weaker (sign-flip test, p ≈ 0.19).
- **Qwen4 is slower.** Where both passed, it typically took 1.5 times as long.

### Why Qwen4's 7 failed runs failed

- **Wrong code, reported as finished (4).** Three of them missed only 1 to 4 hidden tests. from-scratch-hard is still unsolved by either model.
- **Its own check script hung (2).** The tests it had written were already good enough to pass, but a script it wrote to check them never ended, so the run hit the time limit. A timeout counts as a fail.
- **Stopped in the middle of its thinking (1).** Pi accepted the run as finished, with no code written. This matches a known server bug ([oMLX #6141](https://github.com/jundot/omlx/issues/6141)), but I haven't confirmed that it is the cause.

### Limits of this comparison

- **It compares model plus settings, not the model alone.** Each model ran at its own recommended temperature (Qwen4 1.0, Qwen3.6 0.6). The server snapshots show two more differences: 4-bit memory (KV cache) compression was on for Qwen3.6 and off for Qwen4, and multi-token prediction (MTP), which is meant to speed up output, was on for Qwen4 only. So the times compare the two setups, not just the models.
- **Qwen4 often skipped thinking:** in 319 of 668 model calls, against 2 of 451 for Qwen3.6. It may do better or worse once that is fixed.
- **The runs were not interleaved.** Qwen3.6 ran on 2026-12-12 and Qwen4 on 2026-12-16, in two sessions. Scratch files in `/tmp` were not cleared between runs.
- **Qwen4 is newer,** and this repo is public. I can't rule out that it has seen similar tasks.
