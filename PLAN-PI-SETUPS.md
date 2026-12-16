# Plan: test Pi setups, then C and Rust (Phases 7 to 9)

**Goal:** Find out which instructions and tools make Pi better at coding with my local model. Start from stock Pi, add one piece of my own tooling at a time, and keep only what helps. Then do the same in C and Rust.

**Status:** Draft, 2026-12-16. Nothing here is built yet. Each phase starts only after I approve it.

This continues `PLAN.md`. Its defaults, secrets rules, handoff rules and subtask PRs still apply. Phase 6 (Qwen4 vs Qwen3.6) comes first, because these phases use the model that wins it.

## What the first benchmark taught us

Pi's 15 failed runs on Qwen3.6 (`report/summary.md`). These are ideas to test, not proven fixes.

| What went wrong | Runs | Instruction to try |
|---|---|---|
| Said it was done, but the code was wrong | 7 | Before finishing, prove each requirement with a check |
| Used up the output limit, mostly on thinking | 5 | Write a small working version early, then build on it |
| Its tests missed a planted bug | 3 | Write a test for every promise in the docstring |

## Rules for comparing setups

A **setup** is everything added to stock Pi: skills, prompt templates, context files, extensions. Today there is one, `stock`.

- **One change at a time.** Two setups in a comparison differ by one piece.
- **Same task text.** The setup may wrap the task prompt, but the prompt itself stays word for word the same.
- **No task hints.** A setup may hold general working instructions only, nothing written for a benchmark task.
- **Frozen before the run.** The setup's files are fixed before its first run, and every result row records their hash. An edited setup is a new setup.
- **New tasks count most.** The instructions above came from the 15 existing tasks, so those can't prove that an instruction helps in general. Once results on a new task have been used to change a setup, it counts as an existing task.
- **Everything else stays the same:** model, sampling, limits and Pi version. The runner alternates between setups, so neither always goes first.

## What we measure

| Measure | How |
|---|---|
| **Correctness** | Hidden tests: passed or not, plus the share of tests passed |
| **Speed** | Time and tokens per run |
| **False "done"** | The run ended normally and claimed success, but the hidden tests fail |
| **Problem solving** | From the transcript: ran its tests before finishing, recovered from errors, time until the first file was written |
| **Code quality** | Automatic checks (warnings, complexity, size of the change), plus a blind review |
| **Consistency** | Tasks where every attempt passed, only some, or none |
| **Scope** | Files changed that the task didn't ask for |

Hidden tests stay in charge: good-looking code that fails them is still a fail.

**Blind review.** Claude Opus 5.5 (`claude-opus-5-5`) reviews the code of **every run**, without seeing which setup wrote it or whether it passed. Each review is a fresh session that gets the task prompt, the starting code and the final code. It scores four things from 1 to 5, with a written reason that points to the code:

- **Readability:** names, structure, comments where needed.
- **Simplicity:** no needless code or complexity.
- **Design:** fits the existing code, and the approach suits the problem.
- **Robustness:** edge cases and errors are handled sensibly.

It runs through Claude Code on my current plan, so it uses my plan's limits. It must be able to stop at a limit and carry on later. I rate about 10 samples myself first, without seeing Claude's scores. If we disagree too often, its scores are left out. I have the final say. Only benchmark code is sent to Anthropic, never keys, transcripts or other projects.

**A setup is better when** it has:

- more passes, in at most twice the time, **or**
- at least 20% less time, with no visible drop in passes or quality.

When the difference could easily be chance, the result is "can't tell yet", not a win.

## Phase 7: Test the first Pi setup

The first piece is the core of my `/feature` template. The full version can't run unattended: it waits for my OK, and needs an `AGENTS.md` and scripts that only my game projects have.

**`feature-core`** (round 1):

1. Plan in ten lines or fewer, then carry on without waiting.
2. Write the test first, then the code.
3. Run the full test suite and quote its last line.

**`feature-core-proof`** (round 2) adds one step:

4. Go through the request line by line and show the check that proves each part.

Subtasks, one PR each:

- **7A: Swappable setups.** One config file per setup, a `--setup` option for the runner, setup name and hash in every row. Setups are loaded as prompt templates with `--prompt-template`, so they always apply. Pi decides for itself when to load a skill, which would blur the result.
- **7B: New measures.** Add the automatic measures above, and score the saved Qwen3.6 and Qwen4 runs. No reruns needed.
- **7C: Blind review.** Build the review, then compare it with my 10 ratings. Measure how much of my plan's limit one review uses before reviewing a whole round.
- **7D: New tasks.** 5 new Python tasks, 4 of them about adding features. Checked like the others: hidden tests fail on `repo/`, pass on `reference/`, and a blind solve passes. Both setups are frozen before these tasks are run.
- **7E: Round 1.** `stock` vs `feature-core`.
- **7F: Round 2.** `feature-core` vs `feature-core-proof`.
- **7G: Report and handoff.**

Runs per setup in each round, 60 in total:

- The 5 new tasks and the 3 existing add-feature tasks × 6 attempts = 48 runs. These decide the result.
- The other 12 tasks × 1 attempt = 12 runs. These show whether the setup breaks something that worked.

Each round has two setups, so 120 runs. That is roughly 10 hours if Qwen4 wins, less with Qwen3.6. Work out the real number from the Phase 6 times first. With 48 runs per setup, a real jump from 50% to 80% is detected about 83% of the time, and 50% to 75% about 64% of the time. Smaller gains will mostly end as "can't tell yet".

**Done when:** both rounds have all their runs, and the report says for each setup: better, worse or can't tell yet.

- **Deliverable:** `config/setups/`; the 5 new tasks; the updated runner and report; `report/setups.md`; `handoff/phase-7.md`.
- **Verify:** one command, defined in 7A, that checks the results files and rebuilds `report/setups.md`.

## Phase 8: C

1. **Grader:** compile with warnings on, run the hidden tests through pytest, and treat a compile error, crash or hang as a fail. Run the tests with memory-error checks (AddressSanitizer and UndefinedBehaviorSanitizer).
2. **5 pilot tasks,** one per category: bug fix, add feature, refactor, from scratch, write tests. Game-flavoured logic without graphics, such as collision checks, an inventory or a memory allocator, so that they run unattended. Original code only, not copied from my games.
3. **Run** `stock` and the best setup from Phase 7.

**Done when:** all 5 tasks are valid, both setups have a result for every run, and the report says whether the setup also helps in C. Then decide whether to grow to 15 tasks.

- **Deliverable:** 5 tasks in `tasks/`, the C grader, a C section in `report/setups.md`, `handoff/phase-8.md`.
- **Verify:** `uv run runner/validate_tasks.py`, plus the Phase 7 verify command on the C results.

## Phase 9: Rust

The same steps as Phase 8, with these differences:

- Standard library only, and Cargo runs offline, so nothing is downloaded during a run.
- Extra quality checks: Clippy warnings and use of `unsafe`.
- Compile time counts towards the time limit, so measure it before setting limits.

**Done when:** the same as Phase 8, for Rust.

- **Deliverable:** 5 tasks in `tasks/`, the Rust grader, a Rust section in `report/setups.md`, `handoff/phase-9.md`.
- **Verify:** the same as Phase 8, on the Rust results.

## Backlog

Not scheduled. Each one becomes its own comparison.

- The full `/feature`, on C or Rust tasks that have an `AGENTS.md` and scripts like my games.
- The rest of my daily setup, one piece at a time: `/fix`, `/plan`, `/review`, then extensions and the Gondolin sandbox.
- "Write a small working version early", against the output limit.
- Harder C and Rust tasks, based on problems that come up in my games.

## Decisions (2026-12-16, user)

- **60 runs per setup in each round:** 48 that decide the result, 12 that check nothing broke.
- **New tasks stay public.** Both sides of a setup comparison use the same model, so a model that has seen the tests doesn't favour either. If it becomes a problem when comparing new models with old ones, add a few private tasks then.
- **Opus 5.5 reviews every run in depth,** not a sample. I have the final say.
