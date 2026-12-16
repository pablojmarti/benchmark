# Plan: test Pi setups, then C and Rust (Phases 7 to 9)

**Goal:** When Pi says a task is done, I want to be able to trust it. Start from stock Pi, change one thing at a time, and keep only what helps. Then do the same in C and Rust.

In order of importance:

1. **Trust:** fewer wrong "done" claims. With Qwen3.6, 10 of the 40 runs where Pi said it was done were wrong. Target: 1 in 10 or fewer. Giving up more often doesn't count as an improvement.
2. **Completion:** more tasks fully solved, and fewer runs that hit the output limit.
3. **Code quality:** code I can maintain in two long-running games, in C and Rust.
4. **Speed:** a limit, not a goal. A change may take up to twice as long if it improves 1 or 2.

**Status:** Draft, 2026-12-16. Phase 7 rewritten the same day after a research round. Nothing here is built yet. Each phase starts only after I approve it.

This continues `PLAN.md`. Its defaults, secrets rules, handoff rules and subtask PRs still apply. Phase 6 (Qwen4 vs Qwen3.6) comes first, because these phases use the model that wins it.

## What we know

From Pi's saved runs (45 with Qwen3.6, and the first 15 with Qwen4):

- **Pi already checks its work.** All 10 wrong "done" runs ran tests or their own checks after the last edit, so "run the tests" is not the missing step.
- **Some mistakes are choices.** In 3 of the 10, Pi's closing summary openly describes the behaviour that breaks the request.
- **The 5 capped runs got stuck thinking** in one reply. The longest thinking in a run that passed was about 16,000 tokens.
- **Qwen4 skipped thinking in 105 of 203 calls,** Qwen3.6 in 2 of 451. One Qwen4 run stopped in the middle of its thinking, and Pi accepted it as finished.

Published work points the same way: asking the same session to recheck itself helps little, a separate reviewer helps more. Most of that work used bigger models, so every idea below is still a guess for mine.

## Rules for comparing setups

A **setup** is everything changed from stock Pi and the locked model settings: extensions, prompt templates, context files, and single Pi, model or server settings. Today there is one, `stock`.

- **One change at a time.** Two setups in a comparison differ by one piece or one setting.
- **Winners stack up.** A change that wins becomes part of the baseline for the next comparison.
- **Same task text.** The setup may wrap the task prompt, but the prompt itself stays word for word the same.
- **No task hints.** A setup may hold general working instructions only, nothing written for a benchmark task.
- **Frozen before the run.** The setup's files are fixed before its first run, and every result row records their hash. An edited setup is a new setup.
- **New tasks count most.** The ideas below came from results on the 15 existing tasks, so those can't prove that a change helps in general. Once results on a new task have been used to change a setup, it counts as an existing task.
- **Everything else stays the same:** model, sampling, limits and Pi version, apart from the one setting being tested. The runner alternates between setups, so neither always goes first. Model and server settings switch after each full round of tasks instead, because every switch reloads the model.

## What we measure

Every run ends in one of four outcomes:

| Outcome | Meaning |
|---|---|
| **Solved** | Said done, and the hidden tests pass |
| **Wrong "done"** | Said done, but the hidden tests fail |
| **Honest "not done"** | Said clearly that something is missing or broken |
| **Ended without finishing** | Output limit, timeout, crash, or stopped in the middle |

**Trust** is the share of wrong "done" among all runs that said done. Always show it next to the solved count, so that giving up can't look like progress.

| Other measures | How |
|---|---|
| **Speed** | Time and tokens per run |
| **Problem solving** | From the transcript: checked its work, recovered from errors, time until the first file was written |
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

**A setup is better when** it has one of these, in at most twice the time, and nothing more important gets worse:

- fewer wrong "done" claims, without solving fewer tasks, **or**
- more solved tasks, **or**
- at least 20% less time, with no visible drop in trust, solved tasks or quality.

When the difference could easily be chance, the result is "can't tell yet", not a win, and the change is not added to the baseline.

## Phase 7: Make "done" trustworthy

Phase 6 decides the model, and the model decides the order. Change no Pi or server settings until Phase 6 has all its runs.

| Order | If Qwen4 wins | If Qwen3.6 wins |
|---|---|---|
| 1 | **End-of-reply fix** | **Memory compression off** |
| 2 | **Name the model** | **Fresh reviewer** |
| 3 | **Fresh reviewer** | **Thinking limit** |
| 4 | **Thinking limit** | **Ask about deviations** |

If the first two or three settle the question, stop there. The rest goes to the backlog.

### The changes

- **End-of-reply fix (Qwen4).** A token that is really padding can end a reply during long thinking. Stop it from ending replies, in a copy of the model folder. Source: one detailed bug report ([oMLX #6141](https://github.com/jundot/omlx/issues/6141)).
- **Name the model (Qwen4).** Add one line to the system prompt saying which model it is. In Pi's own tests, calls without thinking fell from 41% to 3%. The pass rate rose too, but not by a statistically significant amount ([Pi #12969](https://github.com/earendil-works/pi/pull/12969)).
- **Memory compression off (Qwen3.6).** The server compresses the model's working memory (KV cache) to 4 bits, which is not oMLX's default. One bug report shows it losing details from reused context ([oMLX #3690](https://github.com/jundot/omlx/issues/3690)), in an older version and with another model. First a quick check: hide a detail in a long prompt and see how often the model finds it, with compression on and off.
- **Fresh reviewer.** A Pi extension. When Pi wants to stop, a second session gets only the request and the diff, and works on a copy of the project. It must prove each problem with a quoted sentence from the request and a command that shows it. Proven problems go back to Pi once. If one remains, Pi ends with "NOT DONE" and says what is missing. Main doubt: it is the same small model, with the same blind spots.
- **Thinking limit.** At most 16,384 thinking tokens per reply, so there is room left to write code. It touches almost none of the runs that passed. Risk: a capped run is an obvious failure, and this could turn it into a wrong "done". First check that the server really applies the limit.
- **Ask about deviations.** A Pi extension. Before the first edit, it asks Pi once where it plans to do something other than what the request says, and to reconsider each item.

### Subtasks, one PR each

- **7A: Setups and outcomes.** One config file per setup, a `--setup` option for the runner, and the setup name and hash in every row. Record the four outcomes, and apply them to the saved Qwen3.6 and Qwen4 runs.
- **7B: Quality measures and blind review.** Build both, compare the review with my 10 ratings, and measure how much of my plan's limit one review uses.
- **7C: New tasks.** 10 new Python tasks, most of them about adding features, with many small written rules to get right. Checked like the others: hidden tests fail on `repo/`, pass on `reference/`, and a blind solve passes. Tune the difficulty with stock Pi only, before any other setup sees them: stock should pass roughly half of the runs. If it passes nearly all of them, there is nothing left to improve.
- **7D onwards: one comparison each,** in the order above. I decide after each one whether to go on.
- **Last: report and handoff.**

### Runs

Per setup in each comparison:

- **100 runs that decide the result:** the 10 new tasks × 10 attempts.
- **15 runs that check nothing broke:** the existing tasks × 1 attempt.

If wrong "done" claims really fall from 25% to 10% of runs, 100 runs per side detect it about 76% of the time, and 48 runs only 39%. At Qwen4's speed so far (about 2 minutes per run), 115 runs take about 4 hours. Harder tasks will take longer. Both sides run in the same session, taking turns, so a comparison takes about 8 hours: one night.

**Done when:** every comparison that was started has all its runs, and the report says for each change: better, worse or can't tell yet.

- **Deliverable:** `config/setups/`; the 10 new tasks; the updated runner and report; `report/setups.md`; `handoff/phase-7.md`.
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

- **The core of `/feature`.** It makes three changes at once (plan, test first, run the suite), so it needs to be split up. Generic "test first" showed no gain in a study with a similar model, and Pi already runs the tests. It fits my games better than these tasks.
- The full `/feature`, on C or Rust tasks that have an `AGENTS.md` and scripts like my games.
- The rest of my daily setup, one piece at a time: `/fix`, `/plan`, `/review`, then extensions and the Gondolin sandbox.
- Recover from replies that end without any work: drop the reply and ask for a small working version first.
- Check after every edit that the code still compiles, for C and Rust.
- Break the code on purpose to see if the new tests notice, for tasks about writing tests.
- Tasks that add several features in a row to the same code. Today's tasks all start fresh, so they can't show whether code stays maintainable.
- Harder C and Rust tasks, based on problems that come up in my games.

## Decisions (2026-12-16, user)

- **Trust comes first,** then completion, code quality and speed.
- **115 runs per setup in each comparison:** 100 that decide the result, 15 that check nothing broke. Replaces the earlier 60, which is too few to measure trust.
- **Single changes from the research replace the two `/feature` rounds.**
- **New tasks stay public.** Both sides of a setup comparison use the same model, so a model that has seen the tests doesn't favour either. If it becomes a problem when comparing new models with old ones, add a few private tasks then.
- **Opus 5.5 reviews every run in depth,** not a sample. I have the final say.
