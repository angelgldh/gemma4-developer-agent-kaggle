# gemma4-developer-agent-kaggle

My entry for the [Gemma 4 Developer Agent Competition](https://www.kaggle.com/competitions/gemma-4-developer-agent) on Kaggle.

The goal is to build an autonomous coding agent on a Gemma 4 model that fixes real bugs in Python repositories (SWE-bench style). The submission is a declarative Google ADK agent config (`agent.yaml` plus prompts, sub-agents, skills and optional LoRA adapters), not a CSV of predictions. Score = percentage of hidden tasks whose validation tests pass after applying the agent's patch.

## Repository structure

```
gemma4-developer-agent-kaggle/
├── .claude/                  # Project notes and instructions for Claude Code
├── submission/               # Exactly the contents of submission.zip, nothing else
│   ├── agent.yaml            #   Root agent config (required)
│   ├── eval_config.yaml      #   Per-task budgets: time, tool calls, turns, command timeout
│   ├── configs/              #   Generation settings (e.g. sampling.yaml), loaded via !include
│   ├── prompts/              #   System prompts (.md) for the main agent and sub-agents
│   ├── sub_agents/           #   Sub-agent YAML configs (e.g. a read-only code analyzer)
│   ├── skills/               #   ADK skills: skills/<name>/SKILL.md (+ scripts/*.py run in the sandbox); name = folder,
│   │                         #   kebab-case <= 64 chars, starts with its step (e.g. step4-verify-...)
│   └── adapters/             #   Optional LoRA adapters (weights gitignored, trained on Kaggle)
├── src/                      # Tooling, never shipped in the submission (installed editable: `pip install -e .`)
│   ├── common/constants.py   #   Repo-wide constants (paths, competition ids, allowed models)
│   ├── utils/                #   Plain Python (.venv): package.py (validate + zip), analyze_run.py, upload_dataset.py, playground_cell.py
│   ├── local_eval/           #   Offline Mac eval harness (harness venv): Ollama + Docker sandbox
│   ├── llm_judge/            #   Failure-mode labels per trace, Claude as judge (.venv; headless `claude -p`)
│   └── check.sh              #   Lint + tests + bundle validation + harness self-check (run before commits/long runs)
├── tests/                    # Unit tests (the spec): tests/utils (.venv), tests/local_eval (harness venv)
├── notebooks/                # Local exploration (EDA)
├── kaggle_notebooks/         # Notebooks that run ON Kaggle (pushed with `kaggle kernels push -p <folder>`)
│   ├── debug_run/            #   PRIVATE 31B bench: our experiments dataset on dev12/dev24/OOD-45 (never submitted)
│   ├── eval_bench/           #   Public-ready copy (sample_submission default); unpublished until reviewed
│   ├── playground/           #   PRIVATE interactive 31B: one task / one stage at a time (model loads only in the editor)
│   └── submit/               #   CPU: builds submission.zip from our dataset; this one is submitted
├── experiments/              # submissions_tracker.md (results per version), local_eval_harness.md (harness design),
│   │                         # backlog.md (deferred work)
│   ├── task_sets/            #   Task id lists (dev12, dev24, ...)
│   ├── judge_results/        #   Seed labels for checking the LLM judge (seed_labels.jsonl)
│   └── variants/             #   Experiment bundles: full copy of submission/ + NOTES.md
├── .githooks/pre-commit      # Blocks data/, weights/archives and secrets (git config core.hooksPath .githooks)
└── data/                     # Competition data (gitignored, never commit)
```

### Guiding rule

- **`submission/`** holds only what the Gemma agent sees at scoring time. It mirrors the zip layout one-to-one, so packaging is just zipping this folder, and relative `!include` paths work the same locally and on Kaggle. Only allowed file types go here: `.yaml`, `.yml`, `.md`, `.txt`, `.py` (skill scripts), `.json`, `.safetensors`.
- **Everything else** (analysis, evaluation, training, notes) lives outside `submission/` and is never shipped.

## The data

### `tasks.jsonl` (129 public dev tasks)

| Field | Who sees it | What it is |
|---|---|---|
| `instance_id` | harness | Task ID: repo short name + PR number (e.g. `requests_7433`). Links to `snapshots/<instance_id>.tgz`. |
| `repo` | agent | `owner/repo`; printed in the first prompt line. |
| `base_commit` | harness | Repo state just before the fix. Selects the snapshot and the graph/embedding files (`<repo>_<commit>.json/.npz`). |
| `problem_statement` | agent | The task: usually a PR title + description. Pasted into the first user message. |
| `hints_text` | agent | Optional extra context. **Empty for all 129 public tasks.** |
| `patch` | nobody (answer key) | Reference fix (unified diff). The agent's patch does not need to match it. Removed from the hidden set. |
| `test_patch` | nobody (grader) | Hidden validation tests applied after the agent finishes. Kept private for the hidden set. |
| `created_at` | nobody | Metadata; useful for spotting possible training-data contamination. |

### Where a task comes from

Every public task is **one real, merged GitHub pull request**, split into parts: `problem_statement` = the PR title + description written by the person who made the fix; `patch` = the PR's code changes; `test_patch` = the PR's test changes; `base_commit` = the commit before the PR; `instance_id` = repo + PR number. The original issue (the "please fix this" report) is not included, only linked, and the agent is offline.

Consequences:
- Unlike original SWE-bench (where the agent gets the user's issue), here the agent gets the **fixer's own summary**. About 60% of statements describe the change ("This PR adds…", "Fixes #…", PR templates); about 40% are just a title. Some practically contain the fix, some say almost nothing.
- The agent should read the statement as a **spec of a change that already exists**: names of files, functions and flags in it are reliable pointers.
- The hidden set is "curated from private repositories", probably with the same PR pipeline, but this is not confirmed, so prompts should also cope with issue-style text.

Supporting files: `snapshots/` (one `.tgz` git repo per task), `graphs/` (call graphs, NetworkX JSON), `embeddings/` (256-d vector per function/class), `sample_submission/`, `HARNESS_README.md`.

### How one task is scored

1. **Setup**: the snapshot at `base_commit` is unpacked into `/workspace`.
2. **Agent run**: the agent sees system prompt + tool declarations + a harness-built first message (repo, problem statement, budget, environment rules, graph-tool help, file tree), edits code and calls `submit_patch()`; the harness captures `git diff`.
3. **Fresh copy**: the agent's patch is applied to a clean snapshot; edits to tests or runner config (`conftest.py`, `pytest.ini`, `pyproject.toml`, `tox.ini`, `setup.cfg`, …) are discarded.
4. **Tests**: `test_patch` is applied and pytest runs. **Solved** only if pytest exits 0, at least one test passed, none failed or errored, and no required test was skipped.
5. **Score** = solved tasks / total tasks.

### What the model sees at the start of a task

Three things, before it has looked at any code:

1. **System instruction**: our `prompts/system.md` (fully ours; the main lever).
2. **Tool declarations**: every tool listed in `agent.yaml` (we choose; each costs context).
3. **First user message**, built by the harness:

| # | Section | Source | Varies per task | Our influence | Notes |
|---|---|---|---|---|---|
| 1 | Header (`…task for repository X`) | `repo` | yes | none | Hidden repos are private, so no prior knowledge. |
| 2 | Problem Statement | `problem_statement`, verbatim | yes | only how the system prompt says to read it | PR title + body incl. template noise (HTML comments, checklists) and unreachable links; the useful signal is often 2–3 lines. |
| 3 | Hints | `hints_text` | — | none | Only if non-empty; never present in the public set. |
| 4 | Task Budget (time, tool calls, turns) | our `eval_config.yaml` | no | **yes** | The model reads these numbers, so they shape how fast it works. Session ends at the first limit hit; edits made so far still get scored. |
| 5 | Execution Environment Rules | harness limits | no | command timeout via `eval_config.yaml` `timeout_seconds` | Output cut at 5,000 chars; `read_file` 150 lines / 10k chars per call (jump to line ranges); offline, no pip. |
| 6 | Instructions 0–5 | fixed harness text | no | lines about undeclared tools are dropped | Work in `/workspace`, follow conventions, verify with targeted tests, `submit_patch`, final text reply. No need to repeat in our prompt. |
| 7 | Code Intelligence Tools | harness | no | only appears if graph tools are declared | Tools take symbol names, cost tool calls, miss constant-only modules. |
| 8 | Workspace Layout | `find` on `/workspace`, depth 3, ≤ 200 entries | yes | none | Noisy (READMEs, images); `tests/`, `docs/` shown as names only, so test files must be found with `find`; big repos get truncated. |

Size with the sample submission: ~1k tokens system + ~1.8k first message, out of a 32k context shared with everything that follows.

### EDA findings (`notebooks/01_eda.ipynb`)

- Skewed repos: fastapi 67, rich 48, requests 13, httpx 1. The hidden set uses other, private repos.
- Problem statements are short (median ~420 chars, ~100 tokens; rich ~140). Some contain the fix almost verbatim; others are nearly unguessable from the statement alone.
- Fixes are mostly small (median 1 file, 12 lines); 27 "hard" tasks form a long tail. 49 of 278 changed files are newly created.
- Graphs cover 91–100% of the existing modules a fix touches; misses are constant-only modules and `docs_src`. `search_similar_code` takes a symbol name, not free text.
- First prompt is ~2.8k tokens (system + first message) out of a 32k context; each `read_file` can add ~2.5k.
- Budget: 12 h / ~120 hidden tasks ≈ 6 min per task.
- Public scores are likely optimistic (older tasks may be in training data; some statements leak the fix). Use them to compare configs, not as a forecast.
- Debug set for first runs: `requests_7505 requests_7433 fastapi_13207 fastapi_14186 rich_3905 httpx_3672 fastapi_14297 rich_3675`.

## Packaging

```bash
python src/utils/package.py              # validate + build ./submission.zip
python src/utils/package.py --check-only # validate only
```

The script checks the documented harness rules (one root config, allowed file types, no symlinks, size, `!include` paths, one allowed model, known tools, adapters present, generation limits, `eval_config.yaml` keys) plus our own gotchas (stray `{...}` placeholders in prompts, `timeout_seconds` < 240, time cap x 120 tasks > 12 h, `search_similar_code` risk). It skips hidden files like `.DS_Store` and zips files only, with `agent.yaml` at the root.

Limits: under 3 GiB unpacked (including adapters), one base model for all agents, no symlinks or `..` paths.

## Local eval on the Mac (offline, isolated)

Runs the agent end to end on an Apple-silicon Mac with the official harness: Gemma 4 E4B served by Ollama, every task in
the scorer's Docker image (via Colima), fully offline. Design and status: `experiments/local_eval_harness.md`.

```bash
bash src/local_eval/setup.sh                                   # one-time: tools, harness venv, VM, image, model
bash src/check.sh                                              # before every commit / long run
PY=data/local_eval/venv/bin/python
$PY src/local_eval/calibrate.py --tasks all --name full        # grading only: reference must pass, no-op must fail
$PY src/local_eval/make_task_set.py --n 24 --include experiments/task_sets/dev12.txt --out experiments/task_sets/dev24.txt
$PY src/local_eval/run_local.py --bundle submission \
    --model-alias gemma-4-e4b-it-qat-w4a16-ct --tasks experiments/task_sets/dev12.txt --run-name exp_A
$PY src/local_eval/grade_patches.py data/runs/<kaggle_debug_run>  # re-grade Kaggle patches in the calibrated sandbox
python src/utils/analyze_run.py data/local_eval/runs/exp_A     # summary + per-task timelines + leakage audit
python src/utils/analyze_run.py --compare data/local_eval/runs/exp_A data/local_eval/runs/exp_B
python src/llm_judge/judge_traces.py data/local_eval/runs/exp_A      # failure-mode labels (Claude judge) -> analysis/failure_modes.md
python src/llm_judge/judge_traces.py --compare data/local_eval/runs/exp_A data/local_eval/runs/exp_B
python src/llm_judge/judge_traces.py --eval-seed                     # judge vs experiments/judge_results/seed_labels.jsonl
```

Skill scripts (`<bundle>/skills/*/scripts/*.py`) are tested by `tests/bundles/test_skill_scripts.py`, which finds them
in `submission/` and every variant and runs each on a synthetic git repo (standard library only; they find the repo
from `--repo`, else `$PWD`, else `/workspace`).

In Claude Code, `/judge-run <run>` runs the judge and summarises the result. The judge uses your Claude Code login
(never `ANTHROPIC_API_KEY`; it refuses to start if the key is set). Labels come from a fixed codebook
(`src/llm_judge/codebook.py`); see `experiments/local_eval_harness.md` for the design.

| Piece | File |
|---|---|
| Shared harness setup (Docker, patches, EvalConfig, grade / run agent) | `src/local_eval/session.py` |
| Task sources (tasks, snapshots, wheel policy, held-out flag) | `src/local_eval/task_source.py` |
| Run folders (run_info.json, summary.csv, results, patches) | `src/local_eval/run_recorder.py` |
| Runner (bundle → harness → results folder) | `src/local_eval/run_local.py` |
| Calibration (reference vs no-op patch) | `src/local_eval/calibrate.py` |
| Re-grade another run's patches (e.g. Kaggle debug runs) | `src/local_eval/grade_patches.py` |
| Task sets (stratified, calibrated tasks only) | `src/local_eval/make_task_set.py` |
| Per-task offline wheel sets | `src/local_eval/wheelsets.py` |
| Harness patches (cache key, plugin installs, offline network, keep containers) | `src/local_eval/sandbox_patches.py` |
| Constants (paths, model server, sandbox, wheel policies) | `src/local_eval/constants.py` |
| Sandbox image (competition Dockerfile, pytest pinned) | `src/local_eval/docker/Dockerfile.sandbox` |
| Analysis | `src/utils/analyze_run.py` |

Everything a run produces stays under `data/local_eval/` (gitignored). Local results use E4B, not 31B: use them to
compare agent changes, then confirm promising ones on Kaggle.

## 31B runs on Kaggle (dev24 / OOD-45)

Two notebooks with the same code cells (tests keep them identical, `tests/utils/test_notebooks.py`): the private
`kaggle_notebooks/debug_run` runs our variants; `kaggle_notebooks/eval_bench` is the public-ready copy (defaults to
`sample_submission`, explains itself for other teams; `is_private: true` until published). Settings live in the
notebook's settings cell: `TASK_SET` (`dev12`/`dev24`/`ood45`), `OOD_SUBSET`, `MAX_TASKS`, `DRY_RUN` (stops before
vLLM, runs on CPU). OOD-45 runs through the dataset author's `tools/ood45_harness.py`.

```bash
python src/utils/upload_dataset.py --src experiments/variants/<v> --dataset experiments --yes   # never the submit dataset
# edit TASK_SET in kaggle_notebooks/debug_run/debug_run.ipynb, then (costs GPU quota: ask first)
kaggle kernels push -p kaggle_notebooks/debug_run
kaggle kernels output angelgldh/gemma4-agent-debug-run -p data/runs/<v>_31b_<set>
$PY src/local_eval/grade_patches.py data/runs/<v>_31b_<set> --source public   # or --source ood45
python src/utils/analyze_run.py --compare data/runs/<baseline>/regraded data/runs/<v>_31b_<set>/regraded
python src/llm_judge/judge_traces.py data/runs/<v>_31b_<set>                     # failure modes (always, after re-grade)
python src/llm_judge/judge_traces.py --compare data/runs/<baseline> data/runs/<v>_31b_<set>
```

Grade locally: the notebook's own Phase 2 installs no task dependencies for public tasks and under-counts them.
Costs (31B, ~4 min/task + ~10 min vLLM start): dev24 ~1.8 h wall / ~3.5 h L4x4 quota; OOD-45 (31) ~2.3 h / ~4.5 h.

### Probe sessions (quick A/B on 31B)

Parent and variant in one session on `probe8` (8 dev24 tasks: borderline, fix-quality failures, one control;
`experiments/task_sets/probe8.txt`). The model loads once; tasks run interleaved (task 1 with A then B, ...).
~1.3 h wall / ~2.6 h quota for 2 bundles x 1 repeat. Direction only: confirm a probe win on full dev24.

```bash
python src/utils/upload_dataset.py --src experiments/variants/v4c experiments/variants/v5 --dataset experiments --yes
# settings cell: BUNDLES = ['v4c', 'v5'], TASK_SET = 'probe8', REPEATS = 1 (or 2); push only after asking
kaggle kernels output angelgldh/gemma4-agent-debug-run -p data/runs/probe_<date>
S=data/runs/probe_<date>/runs                       # one complete run folder per bundle (and repeat)
for r in $S/*/; do $PY src/local_eval/grade_patches.py $r --source public; python src/llm_judge/judge_traces.py $r; done
python src/utils/analyze_run.py --compare $S/v4c/regraded $S/v5/regraded          # repeats: $S/v4c_r1/regraded,$S/v4c_r2/regraded
python src/llm_judge/judge_traces.py --compare $S/v4c $S/v5
```

### Playground (interactive, one task at a time)

Separate notebook `kaggle_notebooks/playground` (Kaggle: `angelgldh/gemma4-agent-playground`): no batch cells. Open it in
the Kaggle editor, choose GPU L4 x4, run every cell in order (vLLM ~10-15 min), then call the helpers in new cells.
Quota runs while the session is open, idle time included. The model loads only in an editor session
(`KAGGLE_KERNEL_RUN_TYPE == 'Interactive'`): `kaggle kernels push -p kaggle_notebooks/playground` syncs the code with a
CPU batch run that stops before vLLM.

```python
run_one('fastapi_14448', 'v5')               # ~5 min; each call is a new try
show_trace('fastapi_14448', 'v5')            # compact steps + skill-script markers; paste it into the chat
compare_one('fastapi_14448', 'v5', 'v5b')    # latest tries side by side
```

A new variant is made in the repo (`experiments/variants/v5b`, one change + NOTES.md), then brought into the running
session without a dataset upload: `python src/utils/playground_cell.py experiments/variants/v5b --base
experiments/variants/v5 --clipboard` prints a cell to paste. It checks the session's v5 equals the repo's v5.
Ideas that hold on 2-3 tasks go to a probe session, then to full dev24.

**Scratchpad (one stage at a time, no agent).** Same notebook, cell **Scratchpad**: show the model exactly what one
stage would see and ask it once (seconds per try). Public tasks only.

```python
show_tree('rich_3535')                          # source files; tests=True for the test files
show_tests('rich_3535', 'rich.cells')           # test files importing a module + their skeletons (test examples)
show_skeleton('rich_3535', 'rich/cells.py')     # imports, classes, signatures, line ranges; bodies = ...
show_code('rich_3535', 'rich/cells.py', 1, 40)  # numbered lines
answer = ask(prompt, temperature=0)             # one call to the loaded 31B
check_test('rich_3535', answer)                 # original code, then the reference fix: VALID / DOES NOT REPRODUCE /
                                                #   WRONG TARGET / BROKEN TEST / ENV (dependency missing here)
```
A prompt that works here becomes a stage's instruction file in a bundle, checked with `run_one(..., live=True)`.

**Stages (score each of the four stages on its own).** Same notebook, cell **Stages**. Starting prompts follow the
K Prize 1st place; the scorers read the reference fix and hidden tests (scoring only, never in a prompt or bundle).

```python
t = 'rich_3535'
a = ask(stage_prompt('tests', t)); check_test(t, a)                          # 1 gating: VALID?
a = ask(stage_prompt('files', t)); check_locations(t, a)                     # 2 locating: files found / missed
a = ask(stage_prompt('elements', t, files=parse_files(a))); check_locations(t, a)   #   classes / functions
a = ask(stage_prompt('repair', t, code=code_for(t, a))); check_fix(t, a)     # 3 patching, with stage 2's picks
a = ask(stage_prompt('repair', t, code=oracle_code(t))); check_fix(t, a)     #   or with the right place
check_select(t, [fix1, fix2], [test1, test2])                                # 4 verifying: right pick?
gradable_here(['rich_3535', 'fastapi_14448'])                                # which tasks this notebook can grade
```
`check_fix` says UNGRADABLE (and saves the patch for a Docker re-grade) when the reference fix itself fails the hidden
tests in the notebook (missing test dependencies), so a correct fix is never reported as FAILS.

## Key dates (11:59 PM UTC)

- Nov 25, 2026: entry and team merger deadline
- Dec 2, 2026: final submission deadline
- 1 submission per day, 2 final submissions

## References

- `data/HARNESS_README.md`: official harness guide (agent schema, tools, budgets)
- `data/sample_submission/`: official baseline submission
- `.claude/competition-notes.md`: condensed competition notes
