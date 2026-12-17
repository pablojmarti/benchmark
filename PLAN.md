# Harness Benchmark Plan

**Goal:** Test how well my local model codes in different harnesses (Pi, Claude Code, etc.), so I can make an informed choice about which harness to use.

**Status:** Approved 2026-12-10. Phase 1 done 2026-12-10 (see `handoff/phase-1.md`). Phase 2 done 2026-12-11 (see `handoff/phase-2.md`). Phase 3 done 2026-12-12 (see `handoff/phase-3.md`). Phase 4 done 2026-12-13 (see `handoff/phase-4.md`; the first full run was redone after two runner fixes). Phase 5 done 2026-12-16 (see `handoff/phase-5.md`; the recommendation is in `REPORT.md`). Phase 6 done 2026-12-16 (see `handoff/phase-6.md`; Qwen4 recommended, the result is in `REPORT.md`).

## Starting point

- Pi and Claude Code are installed.
- The local models (Qwen3.6-35B-A3B, Qwen3.8-27B, …) are served from an OpenAI-compatible endpoint, set up in `~/.pi/agent/models.json`.
- The main risk is that Claude Code expects an Anthropic-style API. If the server doesn't support that, add a small local translator (LiteLLM) in Phase 1.

## Defaults (change before starting if needed)

- **Harnesses:** Pi and Claude Code. More can be added later (opencode, aider). Neither is installed.
- **Model:** Qwen3.6-35B-A3B-4bit (chosen 2026-12-10). It is the faster MoE model and the one already used with Claude Code. Qwen3.8-27B (dense) can be a later second run.
- **Task language:** Python, which keeps the hidden tests simple.
- **Attempts per task:** 3, because local models give different results from run to run.
- **Pi runs stock, without my personal setup.** We test the default Pi, not my configured Pi:
  - Call the binary by full path (`/Users/pablo/.nvm/versions/node/v24.22.2/bin/pi`, v1.8.0), never the `pi` shell alias. The alias adds `-e ~/.pi/gondolin-ext` (the Gondolin VM sandbox). A second, older Pi (v1.5.0) sits at `~/bin/pi`; do not use it.
  - Point Pi at a clean config folder with `--agent-dir`. The runner creates it fresh per run and puts only a `models.json` in it, filled in from env vars. This leaves out my `~/.pi/agent` settings (thinking level, compaction, `tool-search`), my extensions (`herdr-agent-state.ts`), and my prompt templates.
  - Also pass `--no-extensions --no-skills --no-prompt-templates --no-session` so nothing else gets discovered.
  - Do not rely on env vars from my shell (`PI_OFFLINE`, `PI_TELEMETRY`, …). The runner sets the env each harness gets.
  - Record the Pi version in the results.
- **Claude Code talks to the local model through its own env vars**, not through `~/.claude`:
  - `CLAUDE_CONFIG_DIR` set to a fresh, empty temp dir per run (decided 2026-12-10; mirrors Pi's `--agent-dir`). Not `~/.claude-local`, which may hold personal setup. `ANTHROPIC_BASE_URL`, `ANTHROPIC_AUTH_TOKEN`, `ANTHROPIC_MODEL` and `ANTHROPIC_DEFAULT_HAIKU_MODEL` (both set to the locked model from `config/model.toml`), `CLAUDE_CODE_MAX_CONTEXT_TOKENS` (the `context_window` from `config/model.toml`; without it Claude Code assumes 1M tokens for an unrecognized model id, decided 2026-12-12), plus the telemetry/traffic switches (`DISABLE_TELEMETRY=1`, `DISABLE_ERROR_REPORTING=1`, `DISABLE_FEEDBACK_COMMAND=1`, `CLAUDE_CODE_DISABLE_FEEDBACK_SURVEY=1`, `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1`, `CLAUDE_CODE_DISABLE_OFFICIAL_MARKETPLACE_AUTOINSTALL=1`).
- **Sampling is locked on the server** (decided 2026-12-10). Claude Code cannot set temperature, so neither harness sets it. Both request the server alias `Qwen3.6-35B-A3B-4bit:bench`, which forces the values in `config/model.toml` (temperature, top_p, top_k, max tokens, thinking on).
- **Thinking on, effort `high`** for every run (decided 2026-12-10, from captured requests). Pi gets `--thinking high`, Claude Code gets `--effort high`. Max output tokens is 32768 for both (Pi `maxTokens`, Claude Code `CLAUDE_CODE_MAX_OUTPUT_TOKENS`). Neither harness sends temperature/top_p/top_k, so the `:bench` profile sets them.
- **Pi uses `openai-completions`** (how I run it day to day). Claude Code uses the Anthropic Messages API.
- **Harness workdirs live outside this repo**, so neither harness finds this repo's `AGENTS.md`/`CLAUDE.md` by walking up parent dirs. The workdir is the fixed, short path `/tmp/hrun/project`, wiped before and after each run (decided 2026-12-12). The first Phase 4 run used a long random `$TMPDIR` path. The model often copied it wrong and wrote files outside the graded workdir, which caused 7 of its 40 failures.
- **Harnesses can't read this repo** (decided 2026-12-12). Each harness runs under macOS `sandbox-exec` with one rule: no reads or writes under the benchmark repo. Everything else stays allowed, so this is not a general sandbox. Why: in the first Phase 4 run, a harness used `find /` to locate the repo and read a task's hidden tests.
- **API key handling (both harnesses):**
  - The key lives only in the macOS Keychain (service `local-llm-benchmark`). I add it myself in my own terminal with `security add-generic-password -a "$USER" -s local-llm-benchmark -w`, so it never enters an agent session. No `.env` file.
  - The base URL is not secret, but the repo is public, so it stays out of git: `config/local.toml` (gitignored, template `config/local.example.toml`) or `LOCAL_LLM_BASE_URL`.
  - The runner reads the key from the Keychain at run time and passes it only in the child process env (`ANTHROPIC_AUTH_TOKEN` for Claude Code, `LOCAL_LLM_API_KEY` for Pi, referenced from the temp `models.json` as `"$LOCAL_LLM_API_KEY"` so the key never touches disk). Never on the command line, so it doesn't show up in `ps`.
  - Coding agents in this repo are blocked from reading the key by deny rules in `.claude/settings.json` (Keychain lookups and `.env` files).
  - The runner never prints or logs the env, and deletes Pi's temp agent dir after each run.
  - Before saving a transcript or result, the runner replaces any occurrence of the key with `<REDACTED>`, and fails loudly if it found one.

## Handoff between phases

Each phase must leave its work so a new agent, in a fresh session with no chat history, can check it and continue.

- **Deliverable:** files on disk at the paths listed under each phase. Chat messages and `runs/` do not count: `runs/` is scratch space. Anything the next phase needs goes outside it.
- **`results/` is local only** (gitignored, decided 2026-12-12): results files and transcripts stay on this machine, because transcripts are large and hard to keep free of personal data in a public repo. The runner still redacts them. What gets committed from Phases 3–5 is code, handoffs, `REPORT.md` and the charts in `report/`.
- **Verify:** one command, listed under each phase, that a fresh agent runs to confirm the phase is done. It exits 0 on success and prints a short summary.
- **Handoff file:** `handoff/phase-N.md`, written when the phase finishes, using `handoff/TEMPLATE.md`. It never contains secrets.
- A phase is done only when its "Done when" criterion is met, its verify command passes and its handoff file exists.

## Phases

Phases 7 to 9 (Pi setups, then C and Rust) are in `PLAN-PI-SETUPS.md`.

### Phase 1: Connect every harness to the same model (about 1 hour)

1. Choose 1 model and lock the settings (temperature, max tokens, context size) so every harness runs the same way.
2. Connect Pi and Claude Code to it, adding the translator if Claude Code needs one. Pi runs stock (see Defaults): full binary path, clean `--agent-dir`, no alias, no Gondolin.
3. Smoke test: each harness creates a hello-world file and runs it with no one at the keyboard (`claude -p`, Pi's non-interactive mode).

**Done when:** both harnesses finish a trivial task unattended, and the Pi run shows no Gondolin or personal config loaded.

- **Deliverable:** `pyproject.toml`; `config/model.toml` (model, base URL, temperature, max tokens, context size, thinking level); `config/harnesses.toml` (binary paths, flags and env var names per harness, no secrets); `runner/smoke.py`.
- **Verify:** `uv run runner/smoke.py` runs both harnesses on hello-world and prints one pass/fail line per harness.
- **Handoff must also record:** whether LiteLLM was needed and why, and which settings each harness actually honours (and how we checked).

### Phase 2: Build the task suite (2–3 hours)

1. Write 15 tasks: one per category × difficulty (5 categories × easy/medium/hard, decided 2026-12-10):
   - fix a bug in existing code
   - add a feature to a small repo
   - refactor across several files
   - build a small project from scratch
   - write tests
2. Each task gets a folder with a starting repo, a prompt, and hidden tests the harness never sees. The hidden tests decide pass or fail.

**Done when:** every task's hidden tests fail on the starting code and pass on a reference solution.

- **Deliverable:** `tasks/<id>/` for every task (layout in `AGENTS.md`); `runner/validate_tasks.py`.
- **Verify:** `uv run runner/validate_tasks.py` prints one row per task (id, category, difficulty, fails on `repo/`, passes on `reference/`) and exits 0 only if every task is valid.
- **Handoff must also record:** the task list with category and difficulty counts, and any task that was hard to make fair.

### Phase 3: Runner and trial run (about 2 hours)

1. Write one script that, for each harness × task × attempt:
   - copies a clean task folder
   - runs the harness unattended with a time limit
   - saves the full transcript
   - runs the hidden tests
2. It records:
   - pass/fail
   - time taken
   - tokens used
   - number of tool calls
   - whether the run timed out or crashed
3. Trial run: 3 tasks × each harness × 1 attempt, then fix whatever breaks.

**Done when:** one command produces a results file.

- **Deliverable:** `runner/run.py`; `results/trial.jsonl` (fields in `AGENTS.md` → Results; local only).
- **Verify:** `uv run runner/run.py --tasks <3 ids> --attempts 1 --out results/trial.jsonl` finishes and writes one row per harness × task.
- **Handoff must also record:** the exact Phase 4 command, the measured time per run, the expected total time, and which fields come out `null` for which harness.

### Phase 4: Full run (unattended, about 5–10 hours of machine time)

- 15 tasks × 2 harnesses × 3 attempts = 90 runs. Hard time limit per run: easy 10 min, medium 20 min, hard 30 min.
- **Rerun (decided 2026-12-12).** The first full run (`results/full-run1.jsonl`, kept locally) had two setup bugs: files written to a garbled workdir path, and one run that read hidden tests. Both are fixed in the runner. Before the full rerun, a short trial (`from-scratch-easy`, `write-tests-medium`, `refactor-hard` × both harnesses × 1 attempt) must pass `--check` with no audit warnings that point to the setup.

**Done when:** all 90 runs have a result, including timeouts and crashes.

- **Deliverable:** `results/full.jsonl` (90 rows); `results/full.log` (progress log); redacted transcripts in `results/transcripts/full/` (the runner writes them there), because `runs/` is scratch. All local only (gitignored).
- **Verify:** `uv run runner/run.py --check results/full.jsonl` confirms 90 rows, no missing harness × task × attempt, and no unredacted key.
- **Handoff must also record:** anomalies seen during the run (endpoint outages, restarts) and whether any runs were redone, and why.

### Phase 5: Report and decision (about 1 hour)

1. Charts comparing pass rate, speed and tokens per harness, plus a breakdown by task type.
2. A short look at why runs failed: bad tool calls, loops, giving up, timeouts.
3. A one-page recommendation on which harness to use and why.

**Done when:** the recommendation is written in `REPORT.md`.

- **Deliverable:** `REPORT.md`; charts in `report/`; `runner/report.py`, which rebuilds the charts from `results/full.jsonl`.
- **Regrade (decided 2026-12-16).** add-feature-hard's two crash tests assumed an append-only commit and failed a whole-file replace (temp file + `os.replace`), which is also atomic. The tests were made design-neutral, and `runner/regrade.py` regraded that task's 6 saved workdirs (both harnesses) into `results/full-regraded.jsonl`; no harness was rerun, because the harnesses never see hidden tests and the prompt didn't change. `results/full.jsonl` stays as recorded. `runner/report.py` reads the regraded file and shows the original grades next to it.
- **Verify:** `uv run runner/report.py` regenerates `report/` without errors.

### Phase 6: Compare Qwen4 with Qwen3.6 (about 2 hours, mostly machine time)

Question: should Qwen4-35B-A3B replace Qwen3.6-35B-A3B as my local coding model? (Added 2026-12-16, user.)

- **Pi only**, the harness recommended in Phase 5: 15 tasks × 3 attempts = 45 runs. The baseline is Pi's 45 Qwen3.6 rows in `results/full-regraded.jsonl`; they are not rerun.
- **Model:** `unsloth/Qwen4-35B-A3B-MLX-4bit`, settings in `config/model-qwen4.toml`, selected with `--model-config`. `config/model.toml` stays the Qwen3.6 baseline.
- **Kept the same:** Pi 1.8.0, its flags, prompts, hidden tests, time limits, thinking effort `high`, 128,000 context, 32,768 output tokens.
- **Different on purpose:** temperature 1.0 instead of 0.6. Each model runs at its own recommended sampling values.

1. Prepare: model selection, profile script, `runner/compare_models.py`.
2. Trial: `from-scratch-easy`, `write-tests-medium`, `refactor-hard` × 1 attempt, into `results/qwen4-trial.jsonl`. It must pass `--check`.
3. Full run, in the background, into `results/qwen4.jsonl`.
4. Write the result into `REPORT.md`.

**Done when:** all 45 runs have a result and `REPORT.md` says which model to use.

- **Deliverable:** `config/model-qwen4.toml`; `runner/compare_models.py`; `report/models/` (one file per comparison); `TESTING-MODELS.md`; the new section in `REPORT.md`; `results/qwen4.jsonl` (local only).
- **Verify:** `uv run runner/run.py --check results/qwen4.jsonl --harnesses pi --model-config config/model-qwen4.toml && uv run runner/compare_models.py`
