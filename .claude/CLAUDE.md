# Project: Gemma 4 Developer Agent Competition (Kaggle)

Kaggle slug: `gemma-4-developer-agent`
URL: https://www.kaggle.com/competitions/gemma-4-developer-agent
Host: Google DeepMind. Repo is private. License for my code: Apache 2.0.

## What this competition is
- Not a "train a model, submit a CSV" competition. I build an **agent config** that fixes real bugs in Python repos (SWE-bench style) using a Gemma 4 model.
- Deliverable: `submission.zip` with `agent.yaml` at the root (Google ADK Agent Config, declarative YAML only, no Python entrypoints). Optional: `prompts/`, `sub_agents/`, `skills/`, `adapters/` (PEFT LoRA `.safetensors`), `eval_config.yaml`.
- Score = % of tasks where my agent's patch makes the hidden validation tests pass (resolution rate). 12 hours total to patch all tasks.
- One base model per submission, chosen from: `gemma-4-31b-it-qat-w4a16-ct`, `gemma-4-12b-it-qat-w4a16-ct`, `gemma-4-e4b-it-qat-w4a16-ct`, `gemma-4-e2b-it-qat-w4a16-ct`. Different agents may use different LoRA adapters on that one base model.
- Submission size limit: 3 GiB unpacked. Allowed file types: yaml, yml, md, txt, py, json, safetensors.

## Dates (verify on the Overview > Timeline page; all 11:59 PM UTC)
- Nov 12: optional paper deadline
- Nov 25: entry and team merger deadline
- Dec 2: final submission deadline
- Limits: 1 submission per day, 2 final submissions.

## Where details live (read on demand, do not load everything)
- `.claude/competition-notes.md`: condensed overview, evaluation, tools, rules.
- `data/HARNESS_README.md`: the authoritative harness guide (about 56 KB). Read only the sections you need.
- `data/sample_submission/`: baseline ADK submission to start from.
- `notebooks/01_eda.ipynb`: EDA of the public tasks; findings, debug set and task field reference are summarised in `.claude/competition-notes.md` and `USAGE.md`.
- `data/tasks.jsonl`: the 129 public dev tasks. `data/snapshots/`, `data/graphs/`, `data/embeddings/` back the tools.

## Repo layout
- `submission/`: the active agent bundle; mirrors the zip layout exactly (configs/, prompts/, sub_agents/, skills/, adapters/), zipped into `submission.zip`
- `experiments/variants/<name>/`: experiment bundles (full copy of `submission/` + `NOTES.md`)
- `src/common/`: repo-wide constants (paths, competition ids, allowed models). Imported by both packages.
- `src/utils/`: plain Python run with `.venv`: bundle validation/zip (`package.py`), run analysis (`analyze_run.py`), dataset upload. **Never imports swegemma or docker.**
- `src/llm_judge/`: failure-mode labels per trace with Claude as judge (`.venv`; headless `claude -p` with the subscription login, never `ANTHROPIC_API_KEY`, never `--bare`): `codebook.py`, `judge_traces.py`, `prompts/judge_instructions.md`. Imports `utils`/`common`; `utils` never imports it.
- `src/local_eval/`: everything touching the harness, run with `data/local_eval/venv`: `session.py` (HarnessSession), `task_source.py`, `wheelsets.py`, `run_recorder.py`, `sandbox_patches.py`, entry scripts `run_local.py`, `calibrate.py`, `grade_patches.py`, `make_task_set.py`
- `tests/utils/`, `tests/llm_judge/`, `tests/bundles/` (skill scripts shipped in bundles), `tests/local_eval/`: unit tests (the spec), synthetic fixtures only
- `kaggle_notebooks/`: notebooks that run on Kaggle: `debug_run` (private 31B bench), `eval_bench` (public-ready copy, unpublished), `submit`. One local notebook per Kaggle notebook; shared cells must stay identical (`tests/utils/test_notebooks.py`)
- `notebooks/`: local exploration (EDA)
- `data/`: competition data and every run output (gitignored, never commit)

## Where does X go (one job per file)
| Content | File |
|---|---|
| Project overview (approach, results, lessons) | `README.md` |
| How to use the repo (commands, setup) | `USAGE.md` |
| Rules and pointers | `.claude/CLAUDE.md` (this file) |
| Facts about the competition, harness, forum | `.claude/competition-notes.md` |
| Local harness design, decisions, status | `experiments/local_eval_harness.md` |
| Results and learnings per version/experiment | `experiments/submissions_tracker.md` |
| Deferred work | `experiments/backlog.md` |
| Candidate changes for the next ladder session (evidence + planned wording) | `experiments/session3_notebook.md` |
| Analysis reports (failure modes, plans for review) | `experiments/reports/*.md` |
| Task sets (ids only) | `experiments/task_sets/*.txt` |
| Failure-mode codebook (labels, fact checks) | `src/llm_judge/codebook.py` |
| Judge seed labels (hand-checked) | `experiments/judge_results/seed_labels.jsonl` |
| Agent skills (procedure + helper scripts) | `<bundle>/skills/<stepN-...>/` inside each bundle (variant or `submission/`); copied with the bundle, never shared |

## Architecture rules (for all new code)
- **No hardcoded values.** Paths, ids, limits, thresholds go in `src/common/constants.py` (repo-wide) or the package's `constants.py`. Per-task-source rules go in a source's `WheelPolicy`, not in code.
- **Classes for stateful things** (sources, sessions, recorders, builders, analyses); small stateless helpers stay module functions.
- **Tests first as the spec.** New behaviour starts with a unit test in `tests/`; synthetic fixtures only, never competition data. Docker-dependent tests get `@pytest.mark.docker`.
- **One shared setup.** Harness setup only through `local_eval.session.HarnessSession`; anything used by two scripts lives in a module, never copied. One entry script per job; extend an existing script before adding one.
- **Harness patches only in `src/local_eval/sandbox_patches.py`**, numbered and explained, with their symbols listed in `PATCHED_SYMBOLS`.
- **Outputs only under `data/`**; every run writes `run_info.json` (via `RunRecorder`).
- **Every script** has a usage docstring and a `USAGE.md` line.
- **Experiments**: one change per variant in `experiments/variants/<name>/` (+ `NOTES.md`: parent, change, hypothesis, target metric); tracker entry + git tag `exp/<name>`; only the winner is copied to `submission/` and tagged `vN`. Held-out sources (OOD-45) are never used to tune.
- **Every run analysis includes the LLM judge.** After a run (local, or Kaggle once re-graded with `grade_patches.py`): `analyze_run.py` (behaviour metrics) **and** `llm_judge/judge_traces.py <run>` (failure modes), then `judge_traces.py --compare <baseline> <run>` next to `analyze_run.py --compare`. Report failure-mode deltas and `fixable_by` together with the solve rate. Judge OOD-45 runs for reporting only.
- **Before every commit and every long run:** `bash src/check.sh` (ruff, tests in both venvs, bundle validation, harness self-check). The pre-commit hook (`.githooks/`, enabled with `git config core.hooksPath .githooks`) blocks `data/`, weights/archives and secrets.
- **Anything bigger than one script** starts in plan mode with a file list the user approves.

## Environment
- Mac laptop with no NVIDIA GPU, so local vLLM/Gemma runs are not possible here. Model training and full evaluation happen in Kaggle notebooks (L4x4 machines, internet disabled, count double against GPU quota, only for notebooks attached to this competition).
- Locally: edit and validate YAML/prompts/skills, analyze tasks, small checks. `swegemma eval` needs Docker or `--sandbox subprocess`.
- Python venv at `.venv` (activate with `source .venv/bin/activate`). Kaggle CLI is authenticated with `kaggle auth login`.

## Hard rules
- Never commit `data/`, model weights, adapters, or credentials. Do not redistribute competition data.
- Never set `ANTHROPIC_API_KEY` in the environment (Claude Code would bill API rates instead of my subscription).
- During the competition: no private sharing of code outside the team; public sharing only on Kaggle. The competition ended 2026-12-02; the GitHub repo is public under Apache 2.0. Competition data still never goes in it.
- The scoring environment is offline and uses only the Gemma model plus harness tools. Do not design anything that needs internet or external APIs at inference time.
- Agent gotchas from the harness: do not modify `pytest.ini` or `conftest.py` in `/workspace`; edits to test files are stripped; put scratch scripts in `/tmp`; call `submit_patch()` last.

## How I want you to work (edit this section to taste)
- I am new to Kaggle. Explain what you are doing and why, especially for non-obvious steps.
- Ask before expensive or irreversible actions (large downloads, long runs, deleting files, git push).
- The 129 public tasks are for development. The hidden test set comes from different (private) repos, so do not overfit prompts to the public tasks.
- Point out leakage, flaky validation, or anything that could make my local score misleading.
- When analysing or comparing runs, always run the LLM judge too (`/judge-run`), not only `analyze_run.py`.
- Run `git status` before commits and check no data or secrets are staged.

## Useful commands
- `kaggle competitions files -c gemma-4-developer-agent`
- `kaggle competitions submissions -c gemma-4-developer-agent`
- `kaggle competitions leaderboard -c gemma-4-developer-agent --show`
- Check `kaggle competitions --help` for the current options, since the CLI changes between versions.
