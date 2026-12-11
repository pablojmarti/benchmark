# Writing a task

Every task is a folder `tasks/<id>/`. The id is `<category>-<difficulty>`, e.g. `bug-fix-easy`. There is exactly one task per category × difficulty, 15 in total.

```
tasks/<id>/
  task.toml        metadata (schema below)
  prompt.md        exact text given to every harness
  repo/            starting code; copied into the harness workdir
  hidden_tests/    pytest tests the harness never sees; decide pass/fail
  reference/       full reference solution; used only to validate the task
```

Check a task with `uv run runner/validate_tasks.py --task <id>` (add `-v` to see pytest output).

## task.toml

```toml
id = "bug-fix-easy"          # must match the folder name
category = "bug-fix"         # bug-fix | add-feature | refactor | from-scratch | write-tests
difficulty = "easy"          # easy | medium | hard
time_limit_s = 600           # fixed per difficulty: easy 600, medium 1200, hard 1800
description = "One line for humans: what the task is and what makes it hard."
```

## Rules

1. **Valid means:** hidden tests fail on `repo/` and pass on `reference/`. The validator also requires the same test count on both sides, and on `repo/` the tests must run and fail. A collection error doesn't count.
2. **Import lazily.** Hidden tests never `import` the task's code at module level. Use a fixture, so a missing module fails each test on its own and the test count stays the same on every run:
   ```python
   import importlib
   import pytest

   @pytest.fixture
   def calc():
       return importlib.import_module("calc")

   def test_add(calc):
       assert calc.add(2, 3) == 5
   ```
3. **Stdlib only.** Code in `repo/` and `reference/` uses only the Python standard library. Any tests the harness can see use `unittest`, not pytest: the harness's `python3` has no pytest (see NOTES.local.md, 2026-12-10).
4. **The prompt is the whole spec.** Hidden tests may check only behaviour that the prompt or the visible code defines: names, signatures, file names, error types and output formats. Never mention hidden tests in the prompt. The same `prompt.md` goes to every harness.
5. **Original tasks only.** Don't copy from HumanEval, MBPP, SWE-bench, LeetCode or similar sets, because the model may have memorised them.
6. **`reference/` is a full copy of the finished repo,** not a diff. Keep it in sync with `repo/` apart from the intended change.

## What the grader provides

Hidden tests run with `python -P -m pytest`, from a temp copy of `hidden_tests/`, never from inside the workdir. A generated `conftest.py`:

- puts the workdir first on `sys.path`, so `import calc` finds the harness's code
- provides a `workdir` fixture (a `Path`) for tests that need to read files or run scripts
- sets `BENCH_WORKDIR` in the environment

Config files in the workdir (`conftest.py`, `pytest.ini`, …) are ignored. Hidden tests may ship their own `conftest.py` and helper files inside `hidden_tests/`.

## Per-category notes

- **bug-fix:** the prompt describes the symptom, not the fix. At least one hidden test reproduces the bug, and the others guard against breaking behaviour that already worked.
- **add-feature:** the prompt describes the new behaviour precisely (names, signatures, edge cases). The hidden tests also check the old behaviour.
- **refactor:** the hidden tests check that behaviour is unchanged and that the new structure exists, e.g. a module exists or a duplicated function is gone. Check structure through imports or the AST, not by grepping text.
- **from-scratch:** `repo/` may be close to empty (a README or stub). The prompt fixes the module names, public functions or CLI, and the output formats.
- **write-tests:** `repo/` has working code and no tests, and the prompt names the test file to write (a `unittest` file). Put mutants (broken copies of the code) in `hidden_tests/mutants/`. The hidden tests run the harness's test file against the reference code, where it must pass, and against each mutant, where it must fail. In `repo/` there is no test file, so the hidden tests fail there.
