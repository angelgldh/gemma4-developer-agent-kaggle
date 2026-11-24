# Offline (local) eval harness: plan and status

Goal: run the agent end to end on the Mac, fully offline and isolated, with the official harness, so improvements can be
tested on our own task sets before using Kaggle quota or a leaderboard slot. Priorities: observability, fidelity to the
scorer, safe unattended runs.

## Architecture

```
macOS host
├── Ollama (native, Metal GPU)                        model: gemma4:e4b-it-qat (E4B QAT, 6.1 GB), 32k context
├── harness venv data/local_eval/venv (Python 3.12)   swegemma 0.2.11, adk_submission 0.2.13, google_adk 1.36.1, litellm
│     └── src/local_eval/run_local.py                 orchestrator: bundle → EvalConfig → tasks → results folder
└── Colima VM (Docker, Rosetta, ~4 CPU / 5 GB)
      └── one container per task: swebench-sandbox:latest (linux/amd64)
            built from the competition's Dockerfile.sandbox (pytest pinned), network none, 4 GB, 2 CPU
            /workspace = task snapshot, /wheels = offline wheel set
```

The agent loop (model calls, reasoning, tool decisions, traces) runs on the host; only the agent's commands and the
grading run inside containers. The agent never sees `patch` or `test_patch`.

## Why Docker (option C) and not a patched subprocess sandbox (option B)

- Fidelity: same image, Python 3.13, base packages, shims and x86 wheels as the scorer.
- Isolation: the agent cannot read the Mac (e.g. `data/tasks.jsonl` with the answers) or touch files outside its container,
  so overnight unattended runs are safe.
- Cost: ~5 GB RAM for the VM on a 16 GB machine; one task at a time. Option B stays as a lighter fallback/dev mode.

## Task sources

| Source | What | When |
|---|---|---|
| `public` | the 129 competition dev tasks (`data/tasks.jsonl`, `data/snapshots/`) | first: calibrate and iterate |
| `ood45` | OOD-45 (rodrigospalma/ood45-bugfix-split): 45 post-release tasks, 17 unseen repos, rewritten user-style statements; per-repo wheels; 14 tasks need `env_overlay` | right after `public` calibration passes |

The runner takes a task source (tasks file, snapshots folder, wheel selection per task), so adding `ood45` is
configuration. Task sets live in `experiments/task_sets/` (ids only; no competition data in git).

OOD-45 is the held-out set: never tune on it; use it for weekly checks and the final selection.

## Build steps

| # | Step | Check | Status |
|---|---|---|---|
| 0 | Install colima + docker CLI (brew), docker SDK in harness venv | versions print | done (colima 0.10.3, docker 29.9.3, SDK 7.2.0) |
| 1 | Start Colima VM with Rosetta | amd64 container prints `x86_64` | done |
| 2 | Build `swebench-sandbox:latest` (linux/amd64) from the competition Dockerfile, pytest pinned to 8.4.2 | Python 3.13, pytest 8.4.2, shims import | done |
| 3 | Per-task wheel sets (`wheelsets.py`) from competition wheels + Zbigniew's extra wheels; his `gold_patch_check.csv` | one version per package, own package excluded | done |
| 4 | `run_local.py`: `--sandbox docker` (default), per-task wheels, offline network, `--keep-containers`; harness patches in `sandbox_patches.py` | single task runs in a container | done (agent run pending) |
| 5 | `src/local_eval/calibrate.py`: grading only, reference patch must pass, no-op patch must fail | table vs Zbigniew's CSV | done: 123/129 calibrated (`full_v1`) |
| 6 | Dev set `experiments/task_sets/dev12.txt` from calibrated tasks; first v1-E4B baseline run | trustworthy local score + traces | done: baseline `v1_e4b_dev12_r1` 1/12 |
| 7 | `src/local_eval/setup.sh` + README section | reproducible on a fresh Mac | written (not yet run on a fresh Mac) |
| 8 | Add `ood45` source + its calibration | reference passes, empty fails | |

## Feasibility spike results (2026-11-11)

- Tool calls parse correctly through Ollama's OpenAI endpoint; prompt caching works.
- Speed (M4 Air): ~400 tok/s prefill, ~21 tok/s generation; agent turn ~10-15 s without long thinking.
- `rich_3905` with v1 retargeted to E4B: 16 calls, 4.4 min, correct patch; graded fail only because the subprocess
  sandbox had no pytest (subprocess venvs inherit the harness env and skip test-dependency installation).

## Issues found and fixed while building (2026-11-11)

1. Harness tar cache bug: unpacked wheels cached under a fixed name and reused for every task → fastapi got
   starlette 1.6.0, rich got the wrong pygments. Fixed: cache key includes the wheel list (`sandbox_patches.py` #1).
2. Harness never injects `pytest_httpbin` / `pytest_asyncio` / `pytest_xdist`, and unpacks wheels over the image's own
   packages (pygments 2.21, rich 15, pydantic 2.14). Fixed: offline pip install of those after injection (#2).
3. `network_mode=none` makes connect-timeout tests fail instantly ("Network is unreachable"). Fixed: internal Docker
   network `swegemma-offline` (no internet, no DNS; unroutable addresses time out) (#3). Local deviation from the scorer.
4. Subprocess sandbox: venv inherits the harness env and skips test-dependency installation (why it lacked pytest).
   Not fixed; Docker is the default.

Smoke calibration after fixes: rich_3905, rich_3064, fastapi_14297, requests_7433 calibrated (reference passes,
no-op fails), all agreeing with Zbigniew's list.

## Full calibration (`full_v1`, 2026-11-11, 71 min)

- Reference patch resolves on 125/129; identical to Zbigniew's scorer-like list on every task graded.
- Not calibrated (6): `fastapi_14186`, `rich_3486` (reference fails here and in his sandbox: broken in the data);
  `fastapi_14851`, `fastapi_14077` (tests pass with a no-op patch: they do not check the change);
  `requests_6757`, `rich_3472` (need Python 3.12; skipped).
- Calibrated: 123 (rich 46/48, fastapi 64/67, requests 12/13, httpx 1/1). `rich_4006` hangs without the fix
  (no-op exit 124 after 300 s): calibrated but slow to grade when the agent's fix is wrong.
- Results: `data/local_eval/calibration/full_v1/results.csv`, test outputs alongside.

## Task sets

- `experiments/task_sets/dev12.txt`: 12 calibrated tasks, stratified repo x difficulty, seed 0, statements >= 150
  chars (`make_task_set.py --calibration full_v1 --n 12`).

## Runs

Results and learnings of every local and re-graded run are in `experiments/submissions_tracker.md` (one place only).

## Re-grading Kaggle runs (`grade_patches.py`)

- `src/local_eval/grade_patches.py <run>` grades another run's patches (Kaggle debug layout or local) in the calibrated
  sandbox and writes `<run>/regraded/summary.csv` (works with `analyze_run.py --compare`).
- The Kaggle debug notebook's own grading under-counts (v1-31B: 1/8 there, 5/7 here; v2-31B: 2/12 there, 6/12 here):
  always re-grade locally.

## Code structure (refactor 2026-11-12)

- `session.py` `HarnessSession`: the only harness setup (Docker, `sandbox_patches.apply()`, EvalConfig, Evaluator,
  offline network, per-task wheel sets); `grade(task, patch)` and `run_agent(task, i, n)`. Used by all entry scripts.
- `task_source.py` `TaskSource` + `WheelPolicy`: tasks file, snapshots, wheel rules, calibration name, held-out flag.
  Sources are registered in `SOURCES`; scripts take `--source`.
- `wheelsets.py` `WheelSetBuilder(source)`; `run_recorder.py` `RunRecorder` (run folder, run_info.json, summary.csv).
- `sandbox_patches.py`: the only harness patches; `self_check()` verifies the patched symbols (run by `src/check.sh`).
- Behaviour check after the refactor: analysis output identical on v1/v2 runs, all 127 buildable wheel-set
  manifests identical, dev12 regenerated identically, Docker golden runs (see below).

## Focused reviews (2026-11-12)

**Fidelity: does local grading match the scorer?**
- Same as scorer: competition Dockerfile (Python 3.13, base packages, `imp`/`telnetlib` shims), linux/amd64,
  harness `verify_task`, 4 GB / 2 CPU containers, agent loop and tools, ADK cache/compaction settings of the official
  notebook. Gold patches pass on 125/129 here and on the same tasks in Zbigniew's independent scorer-like sandbox.
- Deliberate deviations (all recorded in run_info.json): (1) curated per-task wheel sets instead of unpacking every
  wheel (the scorer's environment for hidden tasks is unknown; ours makes reference fixes pass, which is what a correct
  environment must do); (2) internal Docker network instead of `network_mode=none` (only changes connect-timeout tests);
  (3) pytest pinned to 8.4.2; (4) grading-only runs use a 300 s test timeout (agent runs use the bundle's
  `timeout_seconds`, 240 s in v2); (5) local agent runs use a 12-min cap (scorer: the bundle's 7 min) and E4B on Ollama
  (scorer: 31B on vLLM; Ollama may not honour `thinking_budget`, Phase 3 check F).
- Consequence: local resolve rates are comparable between local runs, not to the leaderboard.

**Leakage: can the agent see answers?**
- The agent works only inside its container: `/workspace` = the task snapshot, `/wheels` = its wheel set. The host's
  `data/tasks.jsonl` (patch + test_patch) is never mounted or copied. Graph/embedding tools read base-commit code only.
- Snapshot git history: re-exported (`main` + `export_ref`), HEAD = the working tree, ends before the task's PR.
  Sampled 7 tasks across all 4 repos (rich_3905, fastapi_14463, requests_6592, httpx_3672, rich_3675, fastapi_15800,
  requests_7505): no commit mentions the task's own PR number. `git log -S` in the prompt is therefore safe.
- `analyze_run.py` flags any tool call touching tasks.jsonl, /kaggle/input, test_patch, gold, host paths, `../../`,
  snapshots/ or *.patch outside /workspace; 0 hits in all local and Kaggle runs so far.
- Residual risk: public tasks are merged PRs, so the model may have seen the fix in pre-training (more likely for
  older tasks). Not detectable from traces; another reason OOD-45 (post-release) is the held-out check.

## Check F: does Ollama honour `thinking_budget`? (2026-11-12) No.

- ADK's LiteLlm forwards only temperature/top_p/top_k/max_output_tokens. `adk_submission` bridges the thinking config
  into `extra_body.thinking_token_budget` + `chat_template_kwargs.enable_thinking` (vLLM fields). Ollama's OpenAI
  endpoint ignores both, so locally thinking is uncapped (seen: ~6,000-token turns, ~5 min at ~21 tok/s).
- On Kaggle / the scorer (vLLM) the 4,096 budget applies; 31B had no time-cap hits on dev12. So long-turn timeouts
  in local E4B runs are partly a local artefact: do not tune the bundle against them. Local runs keep the 12-min cap.

## 31B on Kaggle: dev24 and OOD-45 (2026-11-13)

- `kaggle_notebooks/debug_run` (private) and `eval_bench` (public-ready) share every code cell except settings.
  The task lists inside them are checked against `experiments/task_sets/*.txt` and the local OOD-45 calibration.
- OOD-45 on Kaggle goes through the dataset's `tools/ood45_harness.py` (MIT, Rodrigo Palma): per-repo wheel dirs for
  Python 3.12 (`x86_64-cp312`), and it installs each task's dependencies in the subprocess sandbox, which the harness
  does not do. That missing install is the likely reason the notebook under-counts public tasks (2/12 vs 6/12).
- `urllib3_5279` cannot run on Python 3.12, so the private OOD-45 default is 31 tasks (our 32 calibrated minus it).
- The subprocess sandbox does not confine shell commands, so the notebook audits tool-call arguments for
  `/kaggle/input`, `tasks.jsonl`, `test_patch`, ... (`analyze_run.py` flags the same paths after download).
- Variants are uploaded to the private `gemma4-agent-experiments` dataset; the submit notebook reads the latest
  version of `gemma4-coding-agent-dec2026`, so experiments must never go there.
- Checked locally before any push: every code cell compiles and lints clean when concatenated, and the settings,
  task-set, setup and run (DRY_RUN) cells ran against a simulated `/kaggle/input` for private dev24 (24), private
  OOD-45 (31), public OOD-45 (44) and public dev12 with `sample_submission`.
- First runs (2026-11-13): CPU dry run (v3) passed; GPU run v4 = v2 on OOD-45, 31 tasks, 2.3 h wall time. Kaggle's
  grade matched the local Docker re-grade on 31/31 (28 resolved). Download with `kaggle kernels output` into
  `data/runs/<variant>_31b_<set>`; `grade_patches.py --source ood45` re-grades in ~20 min.
- Untracked files in `/workspace` go into `submit_patch`'s diff: a local pytest segfault left a 10 MB `core` file
  that broke `git apply` (great_tables_872/873, E4B). Local great_tables tests crash on the ARM image.

## Failure-mode labels: Claude as judge (`src/llm_judge/`, 2026-11-14)

Why: `analyze_run.py` counts behaviour (timeouts, cap hits, test runs) but not why a task failed. Before choosing
between skills, sub-agents, budgets and LoRA we want every trace labelled from one fixed codebook, so the levers can
be ranked by how many failures they would address.

Design and decisions:
- **Two layers.** Code measures facts (grade, calls, timeouts, pytest exits, files vs the reference). Claude labels the
  root cause from a dossier: statement, facts, numbered timeline (one step per tool call or text-only reply), agent
  patch, reference patch, hidden tests and their output. A label that contradicts a fact is kept but reported as a
  conflict (the facts win). Kaggle runs are graded from `<run>/regraded/` when present.
- **Codebook** (`codebook.py`, 34 labels in 10 phases). The approved 8-phase table, plus resolved efficiency labels and
  `unclear`. Two labels were added while drafting the seed, from patterns the table missed:
  - `flow_malformed_call`: missing or misspelled arguments, non-existent tools, tool calls written as text.
    31B rich_3061 spent 7 calls on `write_file` without a required argument; E4B rich_3535 wrote its calls as JSON
    text and made zero real calls.
  - `verify_irrelevant_tests`: ran a passing test file that never exercises the change, and took it as verification
    (3 of the v3b seed tasks).
- **Headless `claude -p`** with `--json-schema` (output format built from the codebook), `--tools ""`,
  `--system-prompt-file` (instructions + codebook), `--no-session-persistence`, run from a temp dir (no repo
  CLAUDE.md or memory).
  - Never `--bare`: it authenticates only with `ANTHROPIC_API_KEY`.
  - The script refuses to start if that key is set.
  - Binary: `$CLAUDE_BIN`, `claude` on PATH, `$CLAUDE_CODE_EXECPATH`, or the newest VS Code extension build.
- Cached per task by codebook version + dossier hash. Default model sonnet, `--escalate` re-judges low-confidence or
  conflicting results with opus. One call: ~5 s for a ~28k-char dossier.
- **Seed set** (`experiments/judge_results/seed_labels.jsonl`, 20 tasks).
  - Taken from dev runs only: 7 from v2 31B dev12, 9 from v2 E4B, 4 from v3b E4B. No OOD-45 tasks.
  - Drafted by Claude in-session before the judge saw those tasks, and checked against the facts.
  - `reviewed: false` until the user reviews them. Until then, judge agreement with Claude-drafted seeds overstates
    real agreement.
- Rules: OOD-45 labels are for reporting only (held out). The judge sees answers, so its labels drive general changes
  only, never task-specific hints.

- **Judge vs seed (20 tasks, sonnet):**

  | Round | Primary | Phase | fixable_by | Secondary (Jaccard) | Fact conflicts (60 tasks) |
  |---|---|---|---|---|---|
  | 1: first instructions | 50% | 60% | 60% | 0.32 | 8 |
  | 2: revised once | 60% | 65% | 65% | 0.39 | 1 |

  Round 1 showed three judge habits: `understand_misread_spec` for almost any wrong change, "never tested" as the
  primary label when a code mistake came first, and "call cap" when malformed calls had used up the budget. It also
  showed two wrong fact rules: "ignored failure" required our `PYTEST_EXIT` marker, and "never tested" counted
  checks run before any edit (now `checks_after_first_edit`). The single revision (general wording, no task names)
  fixed these. On 3 of the 8 remaining disagreements (requests_7328, fastapi_14986, httpx_3672) the judge's reading
  of the statement looks better than the seed's. The seed was left as drafted for the user's review.
- **First findings (unresolved tasks, primary phase):**
  - v2 E4B dev24 (19 failures): locate 6, budget 4, fix 4, understand 3.
  - v3b E4B dev24 (19 failures): locate 9, fix 5, edit 3, budget 1 (the budget failures are gone, mostly turned into
    locate errors).
  - v2 31B dev12 (6 failures): explore 3, understand, budget, fix 1 each. 31B fails by over-exploring (call cap);
    E4B fails by editing the wrong place.
  - Most common secondary on E4B: `verify_irrelevant_tests` (7-8 tasks) and `verify_ignored_failure` (5-6).

## Tests-first variants and early exits (v5 / v5-skip / v6, 2026-11-20)

- Scripts (bundle skills, stdlib only, markers on the first stdout line, parsed by `analyze_run.py` and the judge):
  `repro_gate.py` (`REPRO_GATE phase= status=`, `decision=NO_REPRO`), `p2p_baseline.py` (`P2P_BASELINE saved=`,
  `P2P_CHECK new_failures=`, `P2P_UNAVAILABLE` when pytest is masked), `candidates.py` (`CANDIDATE name= applied=
  repro= p2p_new=`, `PICKED name=`). Tested in `tests/bundles/test_skill_scripts.py`; a test also fails if any `.pyc`
  lands in a bundle (sibling imports set `sys.dont_write_bytecode`).
- Early exits, mapped from the K Prize winner: per-sample guard = harness `max_time_minutes` + checkpoints at 30/60/85%
  of the budget read from `get_status`; "no test reproduced -> skip" = NO_REPRO after 2 bad attempts or 30% of time
  (v5: budgeted fallback edit; v5-skip: submit immediately; here a skipped task scores 0 and only saves time);
  global "skip after 20 h" guard = not possible in-agent, replaced by the bench mean-time rule.
- Candidates are tested in /workspace itself (apply, test, `git checkout <baseline> -- .` + `git clean`), because the
  repo is installed editable and a git worktree would import the original code.
- Harness behaviour that shapes v6: a turn that ends without `submit_patch` triggers a nudge that re-runs the whole
  root agent, so the analyst skips itself when `{analysis?}` is set and the selector always submits.
- Local caveat: Ollama serves one request at a time, so v6's parallel fixers run serially on the Mac (local v6 time
  is an upper bound; vLLM batches them on Kaggle).

## Probe sessions: fast 31B A/B on Kaggle (2026-11-20)

Why: E4B cannot carry the tests-first routine (v5 E4B 1/18 before the queue was stopped), so variants are judged on
31B, and a full dev24 session per bundle (~2 h) is too slow with ~30 h of quota to Dec 2. Paid cloud GPUs were
considered and dropped (cost; the user prefers Kaggle quota).

- `probe8` (`experiments/task_sets/probe8.txt`): 3 borderline + 4 fix-quality failures + 1 control, chosen from the
  31B dev24 runs v3b/v4b/v4c with the judge. Public dev tasks only; OOD-45 stays held out.
- `debug_run` settings `BUNDLES` (folders in the experiments dataset, uploaded with several `--src`) and `REPEATS`.
  The model loads once; runs interleave per task so every bundle sees the same server conditions. Each run writes
  `runs/<bundle>[_r<k>]/{debug_out,results}`, a complete run folder for the existing tools. `BUNDLES=None, REPEATS=1`
  keeps the old single-run layout.
- `analyze_run.py --compare` counts repeats per task (k/N table, wins/losses by solve rate) instead of overwriting.
- Decision rule: a variant goes to a full dev24 run only if it fixes >= 1 fix-quality task without losing the
  control/borderline ones and its target behaviour moves (judge labels + markers). Probes give direction, not proof;
  probe8 is small and public, so it can be over-fitted.
- Budget: probe A/B ~1.3 h wall (~2.6 h quota); full dev24 confirmation ~2.2 h wall (~4.4 h quota).
- Playground (interactive): its own notebook `kaggle_notebooks/playground` (install, settings, task sets, setup, vllm,
  harness, playground, scratchpad; no run / leak_audit / summary), so nothing in it can stop vLLM or start a batch run.
  Shared cells stay identical to debug_run (tests). `DRY_RUN = KAGGLE_KERNEL_RUN_TYPE != 'Interactive'`: a push syncs
  code on CPU and stops before vLLM; an editor session loads the model. The `playground` cell defines `run_one`
  (`live=True` streams each step) / `show_trace` / `compare_one` / `show_patch`; `harness` holds `make_evaluator`,
  shared with debug_run's batch `run` cell. Variants stay in the repo: `src/utils/playground_cell.py` prints a cell that rebuilds a variant
  from the session's base bundle (changed/added/deleted text files, base checked by sha256, official
  validate_directory). Claude cannot see a live Kaggle session, so `show_trace` output is pasted into the chat.
- Flow: playground (2-3 tasks, anecdotal) -> probe session (probe8, A/B batch) -> full dev24 (timing gate) -> submit.
- Scratchpad (stage-by-stage, no agent): `show_tree` / `show_tests` / `show_skeleton` / `show_code` render what a
  stage would see, `ask` calls the loaded model directly (no ADK system prompt or tools, so a prompt still needs one
  `run_one` check inside a bundle), `check_test` runs a generated test on the original code and with the reference
  fix (VALID = fails before, passes after). It unpacks the snapshot into `scratch/<id>` and puts the workspace first on
  PYTHONPATH (as repro_gate does): the same environment as the agent's Kaggle subprocess sandbox, so a missing
  third-party package shows as ENV, not as a verdict. Public tasks only (asserted in code).
- Stages cell (playground): `stage_prompt('tests'|'files'|'elements'|'repair', task)` (K Prize style prompts; test
  examples ranked leak-free from the issue text: names defined in source files -> tests importing those modules ->
  test files mentioning the names -> test file names; found for 18/24 dev24 tasks), `check_locations` (files and
  innermost classes/functions vs the reference fix), `code_for` / `oracle_code` (numbered code; spans > 80 lines shown
  as signatures + changed windows; oracle median 1.5k chars), `check_fix` (SEARCH/REPLACE applied, hidden test files
  run), `check_select` (generated-test passes vs truth). Grading is calibrated per task: if the reference fix fails
  the hidden tests in the notebook, the verdict is UNGRADABLE, never FAILS. Locally (harness venv) only 9/24 dev24
  tasks are gradable (fastapi/requests lack test deps or pytest plugins such as httpbin); `gradable_here` gives the
  Kaggle number in a session.
- Found while building it: all 129 reference patches in tasks.jsonl lack the final newline (`git apply` calls them
  corrupt; fixed by adding it). fastapi's source tree is 763 files (~22k chars, incl. docs_src), so the tree a
  localization stage sees needs pruning; requests/httpx/rich trees are 0.4-2k chars.

## v7: the issue's examples run by a script (2026-11-21)

- `issue_probe.py` (v7 skill step1): the model passes the statement verbatim (the issue never reaches the sandbox
  otherwise; `run_skill_script(args={...})` becomes `--key value`). The script runs the examples judgement-free and
  stores them in `.git/v7_probe/state.json`. Third-party `ModuleNotFoundError` -> ENV and `NameError` for a name the
  snippet never binds -> INCOMPLETE: neither is reported as the bug.
- Markers `ISSUE_PROBE examples= ran= bug_shown= frames=` / `ISSUE_PROBE_AFTER changed= now_expected= experiments=`;
  analyze_run rows include the use check "tasks with issue_probe as first call".
- Playground `check_probe(task)` scores the step without a model (original code vs reference fix).

## v8 ladder (2026-11-24)

Why: the strong public bundles are all one plain recipe; our trace analysis (124 31B runs, 4,016 calls) found ~22%
of calls wasted: 38% of `edit_file` calls malformed (a long string swallows the next parameter; `run_command` 0/1,544),
`write_file` 97/99 failed (writes to /tmp), skills ~1 call in 7 with no gain, repeat submits (a session only ends on a
text-only reply after `submit_patch`; "every reply must be a tool call" kept it looping).
- Rungs (one change each, kept if the target behaviour measure moves and solves drop by <= 1): R0 v8 (0.22 recipe,
  no time told, no get_status, 30-min ceiling) -> R1 tool trim (+R1b write_file side test, wf4) -> R2 safe heredoc
  edits -> R3 call plan -> R4 tool-usage guidance -> R5 show the bug -> R5b tests-first (prompt-only) -> R6
  thinking / announced time / footer & MEMO -> final: real cap from the curve, ~20 tasks, timing, OOD-45 report-only.
  Call cap fixed at 40. Tasks: probe8 (+ wf4 for R1b, + 3 issue-example tasks for R5).
- Deliberately not tested: multi-agent, skills, LoRA, candidates + test selection, smaller models, graph/embedding
  tools, call caps other than 40, temperature (0.2), single-call prompt tuning, localization helpers.
- Machinery: `build_ladder.py` (embeds committed bundles + per-bundle task lists + hashes; copies install / vllm /
  harness cells from debug_run; ladder cells in `utils/ladder_cells.py`), the snapshot watcher (finds the agent's
  `swegemma_sandbox_*/workspace` by the baseline tag; ignores the later grading sandbox; never writes an empty patch
  after teardown), `grade_patches.py --at-minutes`, `analyze_run.py --ladder` with per-call behaviour measures
  (malformed calls, error categories, repeat-after-error, re-runs without an edit, re-reads, repeat submits, seconds
  after submit, heredoc vs edit_file edits, first successful edit, wasted-call share), the same facts in the judge.
- Caveat: no announced time + 30-min ceiling paces differently from the real scorer; the final session re-measures
  with the real cap.

## Using it in the iteration cycle

1. Idea (from failure labels of the last run) → 2. variant bundle (one change) → 3. overnight A/B on the dev set →
4. `analyze_run.py` compare: wins/losses per task, behaviour metrics, failure labels → 5. decide, log in the ledger,
promote to `submission/` and confirm on Kaggle (31B) / leaderboard.

Caveats: local results are E4B, not 31B (31B solves ~3x more of dev12). Temperature 1.0 means runs vary; decisions
use the agreed rule: judge a change mainly by the behaviour it targets, count solve rate only at >= +3 net tasks on
dev24. Experiment bundles live in `experiments/variants/<name>/` (see CLAUDE.md architecture rules).

## Risks

- Memory (model ~7-8 GB + VM 5 GB + macOS) on a 16 GB Mac: with Chrome/VS Code/Spotify open the Mac swaps
  (2026-11-12: 12 GB swap, grading 20 min/task instead of 20 s). Close other apps for runs; `colima stop` when idle.
- Power and heat (MacBook Air M4, fanless). 2026-11-13: on battery the Mac idle-sleeps despite `caffeinate -i`
  (lost the first OOD-45 calibration); with the lid closed (`pmset disablesleep 1`) model calls went from ~25 s to
  85-126 s after ~25 min (likely thermal throttling), so most tasks timed out with few calls. Runs need AC power and
  the lid open on a hard surface. The queue script pauses on battery and logs the mean Ollama latency of the last 20
  calls; a mean well above ~30 s means throttling and the run is not comparable.
- Rosetta speed for test runs (fallback: native arm64 image + arm64 wheel set).
- Mac quirks in the harness Docker path; tasks that still fail the reference check (adopt Zbigniew's per-task fixes).
