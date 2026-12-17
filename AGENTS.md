# AGENTS.md

Instructions for any agent (Claude Code, Pi, etc.) working in this repo.

## What this repo is

A benchmark that compares **coding harnesses** (Pi, Claude Code, later maybe opencode/aider) running the **same local model**. The output is a recommendation in `REPORT.md` on which harness to use.

`PLAN.md` is the source of truth for scope, phases and "done when" criteria. Read it at the start of every session. Phases 7 to 9 are in `PLAN-PI-SETUPS.md`.

## Start of every session

1. Read `PLAN.md`. Find the current phase: the first phase with no `handoff/phase-N.md` marked `Status: done`.
2. Read the previous phase's handoff (`handoff/phase-<N-1>.md`) and run its verify command. If it fails, fix that first and tell the user.
3. Read `NOTES.local.md` if it exists (running log of decisions and gotchas).
4. Work only on the current phase. Do not start the next phase until the current "Done when" is met and the user agrees.

## End of every phase

1. Run the phase's verify command from `PLAN.md` and confirm it passes.
2. Write `handoff/phase-N.md` from `handoff/TEMPLATE.md`. Assume the reader has none of your chat history.
3. If you stop mid-phase, still write the handoff with `Status: partial`, so the next session can pick up from it.

## Rules

### Fairness (the whole point of the benchmark)

- Every harness uses the **same model and the same locked settings** (temperature, max tokens, context size). Settings live in one config file (`config/model.toml` or similar), never hard-coded per harness.
- Every harness gets the **same prompt text** for a task. No harness-specific hints.
- Harnesses must **never see hidden tests**. Copy only `repo/` and the prompt into the run's working directory; hidden tests are applied after the harness exits.
- Do not tune tasks or prompts to make one harness look better. If a task is broken, fix it for all harnesses and rerun all of them.
- Record failures honestly: timeouts, crashes and refusals are results, not things to retry away.

### Secrets

- `~/.pi/agent/models.json` contains an API key. **Never copy keys into this repo**, transcripts, results or reports. Read them from env vars (e.g. `LOCAL_LLM_API_KEY`, `LOCAL_LLM_BASE_URL`).
- The endpoint key for the benchmark lives in the macOS Keychain (service `local-llm-benchmark`). Only the runner reads it, at run time. Agents must never look it up, print it, or write it to a file. `.claude/settings.json` blocks the obvious ways to do so; do not work around it.
- Do not create a `.env`. If one is ever needed, it is gitignored and blocked for agents.

### Code

- Python for the runner and hidden tests. Use `uv` for dependencies (`uv run`, `pyproject.toml`).
- Keep the runner a single, readable script until it clearly needs splitting.
- Hidden tests use `pytest`. A task passes only if all its hidden tests pass.
- Runs must work unattended: no prompts, a hard time limit per run, and cleanup of child processes on timeout.

### Changing the plan

- If something in `PLAN.md` turns out wrong or impractical, propose the change to the user first, then update `PLAN.md`. Do not silently drift from it.
- Log non-obvious decisions and gotchas (e.g. "Claude Code needs LiteLLM because…") in `NOTES.local.md` with the date.
- `NOTES.local.md` is local only: gitignored, never committed, because the repo is public. Don't `git add -f` it, and don't copy its contents into committed files.

## Layout (planned, create as phases need it)

```
PLAN.md            scope and phases
AGENTS.md          this file
NOTES.local.md     dated log of decisions and gotchas (local only, gitignored)
handoff/           TEMPLATE.md + phase-N.md, one per finished (or paused) phase
config/            locked model settings, harness connection configs (no secrets)
tasks/<id>/
  task.toml        id, category, difficulty, time limit
  prompt.md        exact text given to every harness
  repo/            starting code the harness works in
  hidden_tests/    tests the harness never sees
  reference/       reference solution (used only to validate the task)
runner/            the benchmark script
runs/              per-run workdirs and transcripts (gitignored, large)
results/           results files (JSONL), one row per run, plus transcripts (gitignored, local only)
TESTING-MODELS.md  how to benchmark another model
REPORT.md          final charts summary and recommendation
```

Task categories (from `PLAN.md`): bug fix, add feature, multi-file refactor, small project from scratch, write tests. Difficulty: easy / medium / hard.

## Validating a task

A task is ready only when both are true:

1. Hidden tests **fail** on `repo/`.
2. Hidden tests **pass** on `reference/`.

Check both whenever a task is added or changed.

## Results: one row per run

Fields: `harness`, `model`, `task_id`, `category`, `difficulty`, `attempt`, `passed`, `tests_passed`, `tests_total`, `duration_s`, `tokens_in`, `tokens_out`, `tool_calls`, `status` (`ok` / `timeout` / `crash`), `transcript_path`. Use `null` when a harness does not expose a value; never guess.

## Environment notes

- `pi` is a shell alias (`pi -e ~/.pi/gondolin-ext`). The benchmark uses **stock Pi**: call `/Users/pablo/.nvm/versions/node/v24.22.2/bin/pi` by full path with a fresh `--agent-dir` (only a generated `models.json`) plus `--no-extensions --no-skills --no-prompt-templates --no-session`. Never load Gondolin or anything from `~/.pi/agent`. Do not use the older `~/bin/pi` (v1.5.0). See `PLAN.md` → Defaults.
- Claude Code is at `/opt/homebrew/bin/claude`; unattended mode is `claude -p`.
- LiteLLM is not needed: Claude Code talks to the endpoint's `/v1/messages` directly (smoke test 2026-12-10).
- The endpoint is oMLX behind Cloudflare. Cloudflare returns 403 for Python's default user agent, so set a custom `User-Agent` on any HTTP request.
- Long runs (Phase 4) take hours. Start them in the background and log progress to a file; do not block a session on them.
