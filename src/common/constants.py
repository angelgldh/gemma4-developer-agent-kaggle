"""Repo-wide constants: paths, competition identifiers, model and token limits, bundle/run file names.

Shared by `utils` (.venv) and `local_eval` (harness venv). Package-specific values live in
`utils/constants.py` and `local_eval/constants.py`; nothing else should hardcode these.
"""

from __future__ import annotations

from pathlib import Path

# ---- paths -----------------------------------------------------------------------------------------------------
REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = REPO_ROOT / "data"                       # gitignored: competition data and every run output
SUBMISSION_DIR = REPO_ROOT / "submission"           # the active agent bundle

PUBLIC_TASKS_FILE = DATA_DIR / "tasks.jsonl"        # the 129 public dev tasks (contain the answers: never agent-visible)
PUBLIC_SNAPSHOTS_DIR = DATA_DIR / "snapshots"
GRAPHS_DIR = DATA_DIR / "graphs"
EMBEDDINGS_DIR = DATA_DIR / "embeddings"
COMPETITION_WHEELS_DIR = DATA_DIR / "wheels"
SANDBOX_SCRIPTS_DIR = DATA_DIR / "sandbox"           # the competition's container setup script (setup.py)
OOD45_DIR = DATA_DIR / "ood45"                      # OOD-45 held-out source, converted for the local harness
OOD45_TASKS_FILE = OOD45_DIR / "tasks.jsonl"        # swegemma fields, rewritten (g1) statements only

# ---- bundle and run file names ---------------------------------------------------------------------------------
EVAL_CONFIG_NAMES = ("eval_config.yaml", "eval_config.yml")
KAGGLE_DEBUG_SUBDIR = "debug_out"                   # Kaggle debug runs nest summary.csv + patches/ here
TASK_RESULTS_SUBDIR = "task_results"                # local runs: full TaskResult per task (incl. test_output)
PATCHES_SUBDIR = "patches"
SNAPSHOTS_SUBDIR = "snapshots"                      # ladder runs: <task>/<seconds>.patch while the agent works
REGRADED_AT_PREFIX = "regraded_at_"                # grade_patches.py --at-minutes T writes <run>/regraded_at_<T>/
TEST_OUTPUTS_SUBDIR = "test_outputs"                # grading output per task (<id>.txt)
REGRADED_SUBDIR = "regraded"                        # grade_patches.py writes <run>/regraded/

# ---- competition -------------------------------------------------------------------------------------------------
KAGGLE_OWNER = "angelgldh"
SUBMISSION_DATASET_SLUG = "gemma4-coding-agent-dec2026"   # read (latest version) by the submit notebook
EXPERIMENTS_DATASET_SLUG = "gemma4-agent-experiments"     # variants for 31B debug runs; never read by submit
OOD45_KAGGLE_DATASET = "rodrigospalma/ood45-bugfix-split"
OOD45_KAGGLE_SKIP = ("urllib3_5279",)               # cannot run on the Kaggle notebook's Python 3.12 (dataset README)

# ---- scorer harness settings (HARNESS_README section 7.2, scripts/inference.py) -----------------------------------
COMPACTION_TOKEN_THRESHOLD = 14336   # ADK EventsCompactionConfig.token_threshold: at this prompt size, older events
                                     # are summarised from their text only (tool calls and results are dropped)

# ---- Kaggle notebooks ----------------------------------------------------------------------------------------
KAGGLE_NOTEBOOKS_DIR = REPO_ROOT / "kaggle_notebooks"
PRIVATE_BENCH_NOTEBOOK = KAGGLE_NOTEBOOKS_DIR / "debug_run" / "debug_run.ipynb"   # our variants, 31B
PUBLIC_BENCH_NOTEBOOK = KAGGLE_NOTEBOOKS_DIR / "eval_bench" / "eval_bench.ipynb"  # public-ready copy (unpublished)
PLAYGROUND_NOTEBOOK = KAGGLE_NOTEBOOKS_DIR / "playground" / "playground.ipynb"   # interactive: one task / one stage

ALLOWED_MODELS = frozenset({
    "gemma-4-31b-it-qat-w4a16-ct",
    "gemma-4-12b-it-qat-w4a16-ct",
    "gemma-4-e4b-it-qat-w4a16-ct",
    "gemma-4-e2b-it-qat-w4a16-ct",
})
TOKEN_LIMIT = 32_768                                # vLLM max model length: prompt + max_output_tokens must fit
