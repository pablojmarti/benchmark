# Notes

## 2026-12-10: Pi runs stock, not with my personal setup

- Decision: benchmark the default Pi, not my configured one. Otherwise we measure my setup, not the harness.
- My shell `pi` is an alias (from `dotfiles/pi/pi.zsh`) that adds `-e ~/.pi/gondolin-ext` (Gondolin VM sandbox). The runner must not use it.
- `~/.pi/agent` holds personal config that would leak in: `settings.json` (thinking `medium`, compaction, `+builtin:tool-search`), `extensions/herdr-agent-state.ts`, `prompts/`. A fresh `--agent-dir` avoids all of it.
- `models.json` (has the API key) is needed for the endpoint. The runner writes it into the temp agent dir from `LOCAL_LLM_BASE_URL` / `LOCAL_LLM_API_KEY`; it never goes into the repo.
- Two Pi installs: nvm one is v1.8.0 and comes first on PATH; `~/bin/pi` is a managed launcher on v1.5.0. Use the nvm one by full path.
- `pi.zsh` also exports `PI_OFFLINE=1`, `PI_TELEMETRY=0`, `PI_SKIP_VERSION_CHECK=1`. The runner sets env explicitly rather than inheriting these from my shell.
- Open: the stock thinking level is whatever Pi defaults to. Phase 1 must lock thinking/reasoning in `config/model.toml` the same way for both harnesses.

## 2026-12-10: Claude Code connection and API key handling

- Claude Code reaches the local model via env vars (`ANTHROPIC_BASE_URL`, `ANTHROPIC_AUTH_TOKEN`, `ANTHROPIC_MODEL`, …) with `CLAUDE_CONFIG_DIR=~/.claude-local`. Full list in `PLAN.md` → Defaults.
- Key goes in gitignored `.env` as `LOCAL_LLM_API_KEY`. The runner maps it to `ANTHROPIC_AUTH_TOKEN` (Claude) and into a temp `models.json` (Pi), passes it via env only, and redacts it from transcripts before saving.
- Model decided: `Qwen3.6-35B-A3B-4bit` for both harnesses (was `Qwen3.8-27B-4bit` in the draft plan). The runner takes it from `config/model.toml`.

## 2026-12-10: API key moved from .env to macOS Keychain

- Why: a `.env` in the repo is one `cat` away from any agent working here. The Keychain plus deny rules keeps the key out of agent sessions.
- Key: Keychain service `local-llm-benchmark`, added by me in my own terminal. The runner reads it with `security find-generic-password -s local-llm-benchmark -w`.
- `.claude/settings.json` denies Keychain lookups (`find-generic-password`, `dump-keychain`) and reading/editing `.env` files. Gotcha: Claude Code agents can't run that lookup either, so a human (or the runner launched unattended) must be the one using the key. Runner output must stay redacted.
- Deny rules match patterns only; a script could still read and print the key. Redaction of transcripts is the second line of defence.
- `.env.example` deleted. The earlier entry about `.env` above is superseded.

## 2026-12-10: Each phase ends with a handoff a fresh session can act on

- Why: each phase may run in a new agent session with no chat history. Its output must be on disk and checkable.
- Every phase in `PLAN.md` now lists its deliverable files and one verify command. At the end of a phase, the agent writes `handoff/phase-N.md` from `handoff/TEMPLATE.md`. If work stops mid-phase, the handoff says `Status: partial`.
- The current phase is the first one without a `done` handoff. `AGENTS.md` → "Start of every session" says to run the previous phase's verify command first.
- `runs/` is scratch space. Phase 4 copies redacted transcripts to `results/transcripts/` so Phase 5 does not depend on `runs/`.

## 2026-12-10: Phase 1 setup decisions

- Sampling is locked by a server alias, `Qwen3.6-35B-A3B-4bit:bench`. Why: Claude Code has no temperature setting, and Pi's `samplingParams` applies only to OpenAI-style APIs. Enforcing it on the server is the only way both get the same values. The values live in `config/model.toml`, and the alias on the server must match them. Gotcha: we can't prove from the client side that the server overrides client values. Confirm it in the server config.
- Thinking is on. Pi uses `openai-completions`, the way I use it day to day.
- Claude Code gets a fresh temp `CLAUDE_CONFIG_DIR` per run, not `~/.claude-local`. Agents here are blocked from inspecting `~/.claude*`, so we couldn't confirm that dir is clean. Not using `--bare`: it turns off stock features (CLAUDE.md discovery, hooks, auto-memory), and we test stock.
- Gotcha: the Bash deny rule `*~/.claude*` also matches `~/.claude-local`, and any grep for that string. Use the Read tool on repo files instead.
- Workdirs go in `$TMPDIR`, not `runs/`. A workdir inside this repo would let the harness find `AGENTS.md` by walking up parent dirs, and that file talks about hidden tests.
- The child env is built from scratch: only PATH/HOME/USER/LANG/TMPDIR/TERM are inherited, and the runner's own `.venv` is removed from PATH.
- The endpoint returns 401 on every route without the key, so whether `/v1/messages` exists can't be checked without the key. `runner/smoke.py` probes it.
- Agents can't run `runner/smoke.py` for real because it does the Keychain lookup. I run it myself. `--dry-run` needs no key and shows the exact commands.

## 2026-12-10: First real smoke test

- Both harnesses passed: Pi in 8 s, Claude Code in 13 s. Both requested `Qwen3.6-35B-A3B-4bit:bench`, and both transcripts contain thinking blocks. No Gondolin or herdr strings appear in the Pi output.
- Claude Code talks to the endpoint directly through `/v1/messages`. **LiteLLM is not needed.**
- Gotcha: Cloudflare in front of the endpoint returns 403 for Python's default `Python-urllib` user agent. The runner now sends `bench-runner/0.1`.
- Gotcha for Phase 3: Claude Code's `result.usage` from this server shows `input_tokens: 0`, puts the input in the `cache_*` fields, and shows `thinking_tokens: 0` even though thinking blocks are present. Token counts need care: sum the cache fields, and don't trust thinking_tokens. Pi reports usage in its own events; check it too.
- Claude Code prints a harmless `unrecognized_model` warning on stderr. Its stock tool list includes WebSearch/WebFetch/Workflow, which are part of the stock harness, so we keep them.

## 2026-12-10: Reading server settings from oMLX

- oMLX 0.8.5 exposes `/api/status` (version, running and waiting requests) and the admin API: `/admin/api/models` and `/admin/api/models/<id>/profiles`. Found in `../model-bench` and `../card-runner` scripts.
- `runner/server_info.py` saves them to `config/server-snapshot.json` and compares `:bench` with `config/model.toml`. The admin API may need the oMLX main key, not the benchmark key. Those scripts asked for the "main" key.
- Open fairness risk: Pi has `reasoning: true` and `--thinking medium`, so it may send `reasoning_effort` to oMLX. If oMLX lets the client value override the profile, Pi would think differently from Claude Code. Check oMLX's handling, or stop Pi from sending it.
- Confirmed: the admin API returns 401 for the benchmark key, so it needs the oMLX main key. `server_info.py` asks for it only when run in a real terminal, not through `!` in a Claude session.

## 2026-12-10: Server snapshot and oMLX override behaviour

- `config/server-snapshot.json` taken at 17:42: oMLX 0.8.5. `:bench` matches `config/model.toml`. Base model: `force_sampling: false`, `reasoning_effort_default: "low"`, `thinking_default: true`, `model_context_length: 262144`.
- From the oMLX source (main branch, partly read; summary-level, not verified line by line):
  - With `force_sampling: false`, a temperature/top_p/top_k sent by the client **overrides** the profile. `force_sampling: true` makes the profile win, but only for those three.
  - max_tokens, min_p and presence_penalty: the request value wins over the profile even with force_sampling.
  - Thinking: a profile can lock chat-template keys with `forced_ct_kwargs` (e.g. `["enable_thinking"]`). There is no profile field for reasoning effort. Unknown keys in a profile are dropped silently.
  - How `reasoning_effort` (OpenAI) and `thinking` (Anthropic) requests are handled is in `omlx/api/utils.py` and `anthropic_utils.py`, which weren't read.
- Conclusion: the `:bench` profile alone does not guarantee identical settings. We need to see what each harness actually sends.

## 2026-12-10: Capture mode for request settings

- `uv run runner/smoke.py --capture` puts a local logging proxy (127.0.0.1, random port) between each harness and oMLX. It logs each request's settings to `runs/smoke/<ts>/<harness>.capture.jsonl` and prints a side-by-side table. It never logs headers or message text (`messages`, `system`, `tools`, ...); it logs only counts.
- Tested without the key: a 401 passes through, SSE chunks arrive as they are sent (Node fetch client), keep-alive works, and no message text or key ends up in the log.
- Purpose: to measure what Pi and Claude Code actually send (temperature, max_tokens, reasoning_effort, thinking), since the `:bench` profile cannot force all of it. This proxy could also become the runner's way to make the values equal, if that turns out to be needed.

## 2026-12-10: Captured request settings, and the effort decision

- First `--capture` run (`runs/smoke/20261210-184157`):
  - Pi sends `/v1/chat/completions` with `max_completion_tokens: 32768`, `reasoning_effort: "medium"`, `store: false` and stream usage. It has 4 tools.
  - Claude Code sends `/v1/messages?beta=true` with `max_tokens: 32000`, `thinking: {type: adaptive, display: updates}`, `output_config: {effort: high}` and `context_management` (clear_thinking). It has 12 tools.
  - **Neither sends temperature, top_p or top_k**, so the `:bench` profile decides them. `force_sampling` isn't needed for now.
- Decision (user): effort `high` for both. Pi gets `--thinking high`, Claude Code gets `--effort high`. Max tokens is 32768 for both, via `CLAUDE_CODE_MAX_OUTPUT_TOKENS`. The value lives in `config/model.toml` → `[thinking] effort`.
- The tool count difference (4 vs 12) and Claude's `context_management` are part of each stock harness, and we keep them.
- Still unknown: whether oMLX maps Anthropic `output_config.effort` and OpenAI `reasoning_effort` to the same thing (that code is in `omlx/api/anthropic_utils.py` and `utils.py`, which weren't read). If results look skewed, check this first.
- The proxy printed ConnectionResetError tracebacks when clients closed idle sockets. These are harmless and now suppressed.
- Confirmed by `runs/smoke/20261210-185514`: Pi sends `reasoning_effort: high` and `max_completion_tokens: 32768`; Claude Code sends `output_config.effort: high` and `max_tokens: 32768`. Both pass. The fairness check is closed.

## 2026-12-10: Phase 2 task suite decisions

- 15 tasks, one per category × difficulty (5 × 3), not about 12. Phase 4 becomes 90 runs. `PLAN.md` updated (user decision).
- Starting repos are stdlib-only. Any tests the harness can see use `unittest`, because pytest is not installed in the `python3` the harnesses get (pyenv 3.15.3). Why: a harness hunting for pytest could `pip install` it into the global Python, which adds noise and changes the machine. Hidden tests stay pytest, run by the runner through `uv`.
- Hard time limit per run: easy 600 s, medium 1200 s, hard 1800 s, stored as `time_limit_s` in each `task.toml`. Worst case for Phase 4, if everything times out, is about 30 h; expected time is far less.
- Hidden tests import the code under test inside a fixture, not at module level, so a missing module fails each test on its own and `tests_total` stays the same on every run.
- "Write tests" tasks are graded with mutants: the harness's tests must pass on the reference code and fail on each planted mutant.
- Git repo created 2026-12-10 (`main` = Phase 1). Phase 2 work is on branch `phase-2-task-suite`.

## 2026-12-10: Repo made public; endpoint URL and work email removed from history

- The repo went public (needed for the GitHub App the agent uses to push and open PRs). Everything committed must be safe to publish.
- History was rewritten with `git filter-repo`: the commit email became the GitHub noreply address, and the endpoint hostname was replaced with `llm.example.invalid` in every past commit.
- The endpoint URL now lives in `config/local.toml` (gitignored, template `config/local.example.toml`), or in `LOCAL_LLM_BASE_URL`. `runner/benchconfig.py` loads it. `server_info.py` no longer writes it into `config/server-snapshot.json`.
- `*.pem` is gitignored as a backstop (the App's private key lives in `~/.config/benchywenchy-agent/`, outside the repo).
- For Phase 3: before saving transcripts or results, redact the endpoint URL and `/Users/<name>` paths as well as the key, because `results/transcripts/` will be public.
- Agent git identity: commits and pushes come from the GitHub App `benchywenchy-agent-pjm[bot]`, through this repo's local git config. No agent uses the user's credentials.
- Commit signing: skipped (user, 2026-12-10). Only the App can push, and the ruleset forces every change through a PR the user reviews. If it's wanted later: the bot's commits can only show "Verified" if they're created through the GitHub API (`createCommitOnBranch`), and the user's own commits need their own signing key.
