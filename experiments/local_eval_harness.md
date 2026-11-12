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

## Baseline `v1_e4b_dev12_r1` (2026-11-12, ~95 min)

- v1 prompt, E4B, 12-min cap, 28 calls: resolved 1/12 (fastapi_14463). Mean 12.4 calls, 7.5 min per task. No leaks.
- Main finding: the v1 test command (`pytest ... > /tmp/out.txt 2>&1; tail ...`) always returns exit 0, so the agent
  thinks its patch is fine; 4 rich patches broke 12-63 existing tests. See the tracker's learnings for the rest.

## v2 `v2_e4b_dev12_r1` (2026-11-12, ~100 min)

- Prompt fix (visible pytest exit code): 2/12 (+requests_6592, no losses). Patches that reached the test step stopped
  breaking existing tests. 5 timeouts from long/no-tool-call turns and re-reading after compaction. Details in the tracker.

## Re-grading Kaggle runs (`grade_patches.py`)

- `src/local_eval/grade_patches.py <run>` grades another run's patches (Kaggle debug layout or local) in the calibrated
  sandbox and writes `<run>/regraded/summary.csv` (works with `analyze_run.py --compare`).
- v1-31B debug run (2026-11-11): Kaggle notebook said 1/8; re-graded **5/7 calibrated**. The notebook's grading is not
  usable; always re-grade locally. 31B is much stronger than E4B (E4B v1: 1/12 on dev12).

## Using it in the iteration cycle

1. Idea (from failure labels of the last run) → 2. variant bundle (one change) → 3. overnight A/B on the dev set →
4. `analyze_run.py` compare: wins/losses per task, behaviour metrics, failure labels → 5. decide, log in the ledger,
promote to `submission/` and confirm on Kaggle (31B) / leaderboard.

Caveats: local results are E4B, not 31B; temperature 1.0 means runs vary, so the first experiment is A vs A to
measure noise.

## Risks

- Memory (model ~7-8 GB + VM 5 GB + macOS); `colima stop` when not evaluating.
- Rosetta speed for test runs (fallback: native arm64 image + arm64 wheel set).
- Mac quirks in the harness Docker path; tasks that still fail the reference check (adopt Zbigniew's per-task fixes).
