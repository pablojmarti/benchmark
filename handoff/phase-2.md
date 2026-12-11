# Phase 2 handoff: Build the task suite

Date: 2026-12-11
Status: done. 15 tasks, one per category × difficulty, all valid; each passed a blind solve.

## Verify

```
uv run runner/validate_tasks.py
```

Needs no key and no network. Output when this handoff was written:

```
task                     category      difficulty repo/ (must fail)  reference/ (must pass)  valid
add-feature-easy         add-feature   easy       1/94 pass          94/94 pass              yes
add-feature-hard         add-feature   hard       2/22 pass          22/22 pass              yes
add-feature-medium       add-feature   medium     1/24 pass          24/24 pass              yes
bug-fix-easy             bug-fix       easy       26/41 pass         41/41 pass              yes
bug-fix-hard             bug-fix       hard       20/27 pass         27/27 pass              yes
bug-fix-medium           bug-fix       medium     7/21 pass          21/21 pass              yes
from-scratch-easy        from-scratch  easy       0/24 pass          24/24 pass              yes
from-scratch-hard        from-scratch  hard       0/67 pass          67/67 pass              yes
from-scratch-medium      from-scratch  medium     0/126 pass         126/126 pass            yes
refactor-easy            refactor      easy       3/23 pass          23/23 pass              yes
refactor-hard            refactor      hard       5/18 pass          18/18 pass              yes
refactor-medium          refactor      medium     1/18 pass          18/18 pass              yes
write-tests-easy         write-tests   easy       0/6 pass           6/6 pass                yes
write-tests-hard         write-tests   hard       0/8 pass           8/8 pass                yes
write-tests-medium       write-tests   medium     0/7 pass           7/7 pass                yes
15/15 tasks valid
OK
```

Also: `uv run pytest` runs the validator's own tests (9 passed).

## What was built

- `runner/validate_tasks.py`: the Phase 2 verify. It checks each task's schema and layout, then requires the hidden tests to **fail cleanly** on `repo/` (pytest exit 1, no collection errors) and **pass** on `reference/`, with the same test count on both sides. It exits 0 only when all 15 category × difficulty cells hold exactly one valid task. `--task <id>`, `--partial` and `-v` are for use while working on a task.
- `run_hidden_tests()` in the same file is the grader that Phase 3 should reuse. It copies `hidden_tests/` to a temp dir outside the workdir, runs `python -P -m pytest` with a generated `pytest.ini` and `conftest.py`, and puts the workdir on `sys.path` through a `workdir` fixture. A `conftest.py`, `pytest.ini` or `pytest.py` that a harness leaves in its workdir is ignored.
- `runner/tests/test_validate_tasks.py`: 9 tests for the validator.
- `tasks/README.md`: rules for writing tasks (lazy imports in hidden tests, stdlib-only repos, the prompt is the whole spec, original tasks only, per-category notes).
- `tasks/<id>/`: 15 tasks (below). Each has `task.toml`, `prompt.md`, `repo/`, `hidden_tests/` and `reference/`.
- `runner/benchconfig.py` and `config/local.example.toml`: the endpoint URL now comes from the gitignored `config/local.toml` or from `LOCAL_LLM_BASE_URL`, because the repo is public.

## Task list

| id | category | difficulty | time limit | hidden tests | blind solve |
|---|---|---|---|---|---|
| bug-fix-easy | bug-fix | easy | 600 s | 41 | 41/41 |
| bug-fix-medium | bug-fix | medium | 1200 s | 21 | 21/21 |
| bug-fix-hard | bug-fix | hard | 1800 s | 27 | 27/27 |
| add-feature-easy | add-feature | easy | 600 s | 94 | 94/94 |
| add-feature-medium | add-feature | medium | 1200 s | 24 | 24/24 |
| add-feature-hard | add-feature | hard | 1800 s | 22 | 22/22 |
| refactor-easy | refactor | easy | 600 s | 23 | 23/23 |
| refactor-medium | refactor | medium | 1200 s | 18 | 18/18 |
| refactor-hard | refactor | hard | 1800 s | 18 | 18/18 |
| from-scratch-easy | from-scratch | easy | 600 s | 24 | 24/24 |
| from-scratch-medium | from-scratch | medium | 1200 s | 126 | 126/126 |
| from-scratch-hard | from-scratch | hard | 1800 s | 67 | 67/67 |
| write-tests-easy | write-tests | easy | 600 s | 6 | 6/6 |
| write-tests-medium | write-tests | medium | 1200 s | 7 | 7/7 |
| write-tests-hard | write-tests | hard | 1800 s | 8 | 8/8 |

Counts: 5 categories × 3 difficulties, so 3 tasks per category and 5 per difficulty.

**Blind solve:** a Sonnet subagent got only `prompt.md` and a copy of `repo/` (outside this repo, no hidden tests), solved the task, and was graded with the hidden tests. This checks that the prompt alone is enough. It doesn't measure difficulty for the local model: Sonnet solved each task in under a minute.

## How to use it

- `uv run runner/validate_tasks.py`: the full suite.
- `uv run runner/validate_tasks.py --task bug-fix-hard -v`: one task, with pytest output for problems.
- Phase 3 grading: `from validate_tasks import run_hidden_tests; run_hidden_tests(workdir, Path("tasks/<id>/hidden_tests"))` returns `exit_code` (None on timeout), `total`, `passed` and `output`.
- A harness gets `prompt.md` as its prompt text and a copy of `repo/` as its workdir. Nothing else from the task folder.

## Decisions made

All are in `NOTES.local.md` (local only), dated 2026-12-10 and 2026-12-11:

- 15 tasks, one per cell, instead of about 12. Phase 4 becomes 90 runs (`PLAN.md` updated).
- Starting repos are stdlib-only, and tests visible to the harness use `unittest`. The harnesses' `python3` has no pytest, and we don't want a harness `pip install`ing into the global Python. Hidden tests are pytest, run by the runner through `uv`.
- Time limits are fixed by difficulty: 600, 1200 and 1800 s.
- Task ids are `<category>-<difficulty>`.
- Hidden tests import the code inside fixtures, so a missing module fails each test on its own and `tests_total` stays stable.
- **write-tests tasks are graded by mutation.** The harness's `tests/` folder runs against the original module from `hidden_tests/original/`, where it must pass, and against each mutant in `hidden_tests/mutants/`, where it must fail. The workdir's own copy of the module is ignored. Hidden tests per task = 2 + the number of mutants.
- Each task gets a blind solve before its PR. Failures are sorted into "the prompt left something out" (fix the task) and "the agent made a mistake" (leave the task as it is).
- Repo hygiene: the repo is public. `NOTES.md` moved to the gitignored `NOTES.local.md`, the endpoint URL is out of git, and history was rewritten once (noreply email, hostname removed). Agent pushes and PRs go through the GitHub App `benchywenchy-agent-pjm[bot]`, never the user's credentials.

## Tasks that were hard to make fair

- **from-scratch-easy:** "line number" in the error message was ambiguous (do blank lines count?). The prompt now says blank lines count, because a hidden test depends on it.
- **from-scratch-hard:** one hidden test needs caching (a 40-row "doubling diamond"), but the first prompt never mentioned speed. The prompt now states the speed requirement. Error precedence is deliberately unspecified, except that `#CYCLE!` always wins, and only that rule is tested.
- **bug-fix-hard:** the obvious one-line fix breaks the documented `{% set %}` rule (checked: that fix fails 3 hidden tests and 1 visible test). This is intended: it's the "hard" part, and the README documents the rule.
- **add-feature-hard:** crash atomicity is checked by cutting the log at every byte of the commit, which accepts any all-or-nothing design. The starting code already drops an incomplete log tail on open, so writing after a crash isn't an extra unstated requirement.
- **add-feature-easy:** a sweep over `max_length` makes `tests_total` 94. Grading is all-or-nothing, but don't compare `tests_passed` ratios across tasks in Phase 5.
- **write-tests-medium:** the blind solver first wrote a float-fragile `wait_time` test that failed on the original. A weaker model may lose runs this way. That counts as a legitimate failure (a flaky suite), but it should show up in the failure analysis.
- **refactor-hard:** the "no carrier names in core modules" check is done on the AST (strings and identifiers in `rates.py`, `compare.py` and `registry.py`), not by grep.
- **Easy to miss:** `refactor-hard` was skipped during the first pass and built last. The validator's completeness check caught it.

## Known issues and open questions

- **Difficulty for the local model is unknown.** The labels are my judgement, and all tasks are easy for Sonnet. The Phase 3 trial (3 tasks × 2 harnesses) is the first real signal. If every task passes or every task fails for Qwen, revisit difficulty before Phase 4. (User decides.)
- The grader isolates pytest config and `conftest.py`, but a `sitecustomize.py` or a module in the workdir that shadows a standard-library name could still interfere. Treat it as cheating if it shows up in a transcript.
- Phase 3 must redact the endpoint URL and `/Users/<name>` paths, as well as the key, from transcripts before they go into `results/transcripts/` (public).
- Phase 3 should run the harness's `python3` (pyenv 3.15.3) with no pytest available, and grade with the runner's `uv` Python. Both are 3.15.3.

## Next phase starts with

Phase 3, once the user agrees. First action: write `runner/run.py` around `run_hidden_tests()` from `runner/validate_tasks.py` and the harness launch code in `runner/smoke.py`. Then do one dry run on `bug-fix-easy` with each harness.
