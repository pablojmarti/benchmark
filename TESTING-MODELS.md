# How to test another model

Runs a new model on the same 15 tasks with stock Pi, and compares it with a model that was tested before. Expect 45 runs: 1.4 hours with Qwen3.6, 2.6 hours with Qwen4.

**You** run the steps that need the server's main key. An agent can do the rest, but starts a run only when you say so.

## Before you start

- The oMLX server is on and idle, and the work VPN is off.
- Pi has the same version as in the runs you compare with (`harness_version` in the results file; 1.8.0 so far). With another version, rerun the older model too. `compare_models.py` warns if they differ.
- Don't change the runner, Pi, the model or the server settings until all 45 runs are done.

## Steps

The examples use the name `newmodel`. Replace it everywhere.

1. **Write the config.** Copy `config/model-qwen4.toml` to `config/model-newmodel.toml`. Change `id`, `base_model` and `[sampling]` (the model maker's recommended values), and update the comments. `base_model` must match the name oMLX shows, and `id` is that name plus `:bench`. Leave the context window, output cap and thinking effort alone. `uv run pytest -q` checks this.

2. **Create the server profile** (you, in your own terminal):

   ```
   sh config/create-bench-profile.sh config/model-newmodel.toml
   ```

3. **Check and save the server settings** (you, in your own terminal):

   ```
   uv run runner/server_info.py --model-config config/model-newmodel.toml
   ```

   Compare the saved `config/server-snapshot-model-newmodel.json` with the other model's. Note any difference, such as KV-cache compression: it belongs in the limits of the result. Qwen4 has no saved snapshot yet: run the same command with `config/model-qwen4.toml` first.

4. **Trial, 3 runs:**

   ```
   uv run runner/run.py --model-config config/model-newmodel.toml --harnesses pi --attempts 1 --tasks from-scratch-easy write-tests-medium refactor-hard --out results/newmodel-trial.jsonl
   uv run runner/run.py --check results/newmodel-trial.jsonl --model-config config/model-newmodel.toml --harnesses pi --attempts 1 --tasks from-scratch-easy write-tests-medium refactor-hard
   ```

   The first command must report the alias as `found`. The server also answers for model names that don't exist, so this is the only proof that the right model is used. Go on only if the check ends with `OK` and no warning points to the setup.

5. **Full run, 45 runs, in the background:**

   ```
   caffeinate -i uv run runner/run.py --model-config config/model-newmodel.toml --harnesses pi --attempts 3 --out results/newmodel.jsonl >> results/newmodel.log 2>&1
   ```

   If it stops, run the same command again. It skips the finished runs.

6. **Check and compare:**

   ```
   uv run runner/run.py --check results/newmodel.jsonl --harnesses pi --model-config config/model-newmodel.toml
   uv run runner/compare_models.py --base results/qwen4.jsonl --new results/newmodel.jsonl
   ```

   Each comparison gets its own file in `report/models/`. The Qwen3.6 baseline is `results/full-regraded.jsonl`.

7. **Write the result into `REPORT.md`,** including its limits.

## Reading the result

- 45 runs per model only show big differences. 38 against 30 passes was not enough (p ≈ 0.08).
- Look at the results per task. A few tasks can account for the whole gap.
- Failures count as they are. Don't rerun a timeout or a crash to get a better result.

## Scratch files in `/tmp`

After each run, the runner deletes what the run left in `/tmp`, so the next run can't pick it up. It deletes only files and folders that the run's own tool calls name and that weren't there before. It can miss a file whose name a script makes up while running.

**The Qwen3.6 and Qwen4 runs (2026-12-12 to 2026-12-16) didn't have this cleanup,** and some of their scratch files are still in `/tmp`. The cleanup leaves those alone, because they were there first. `--check` warns when a run uses a `/tmp` file it didn't create.
