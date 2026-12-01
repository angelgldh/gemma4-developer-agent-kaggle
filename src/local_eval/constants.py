"""Constants for the local eval harness (`local_eval`, harness venv data/local_eval/venv).

Per-task-source rules (which wheels a task gets, which tasks are excluded) live in each TaskSource's WheelPolicy
(task_source.py), so adding a source (e.g. OOD-45) is configuration, not code.
"""

from __future__ import annotations

from common.constants import COMPACTION_TOKEN_THRESHOLD, DATA_DIR, OOD45_DIR, OOD45_KAGGLE_DATASET
from common.constants import OOD45_TASKS_FILE as OOD45_TASKS_FILE  # re-exported (local_eval reads C.<name>)
from common.constants import REGRADED_SUBDIR as REGRADED_SUBDIR  # re-exported

# ---- folders (all under data/, gitignored) ---------------------------------------------------------------------
LOCAL_EVAL_DIR = DATA_DIR / "local_eval"
RUNS_DIR = LOCAL_EVAL_DIR / "runs"
CALIBRATION_DIR = LOCAL_EVAL_DIR / "calibration"
WHEELSETS_DIR = LOCAL_EVAL_DIR / "wheelsets"
EXTRA_WHEELS_DIR = LOCAL_EVAL_DIR / "zk_wheels"         # zbigniewkirchner/gemma-4-agent-local-eval-wheels
ZK_GOLD_CHECK_CSV = EXTRA_WHEELS_DIR / "gold_patch_check.csv"
ZK_GOLD_COLUMN = "gold_passes_scorer_like"
CALIBRATION_RESULTS = "results.csv"
DEFAULT_CALIBRATION = "full_v1"                         # calibrate.py run that defines "calibrated" public tasks

# ---- OOD-45 held-out source (rodrigospalma/ood45-bugfix-split, CC BY 4.0) ---------------------------------------
OOD45_DATASET = OOD45_KAGGLE_DATASET
OOD45_RAW_DIR = OOD45_DIR / "meta"                       # dataset files as downloaded (tasks.jsonl, wheels/, ...)
OOD45_SNAPSHOTS_DIR = OOD45_DIR / "snapshots"
OOD45_WHEEL_HOUSE = OOD45_DIR / "wheels" / "house"
OOD45_WHEEL_SET = "x86_64-cp313"                         # matches the Docker sandbox image
OOD45_FLAGS_FILE = OOD45_DIR / "task_flags.json"         # env_overlay / interface_hint / spec_added ... per task
OOD45_CALIBRATION = "ood45_v1"

# ---- model server (Ollama, OpenAI-compatible) -------------------------------------------------------------------
OLLAMA_API_BASE = "http://localhost:11434/v1"
OLLAMA_VERSION_PATH = "/api/version"
OLLAMA_DEFAULT_MODEL = "gemma4:e4b-it-qat"
OLLAMA_API_KEY = "ollama"                               # any non-empty string; Ollama ignores it
LITELLM_PROVIDER_PREFIX = "openai/"

# ---- Docker sandbox ------------------------------------------------------------------------------------------------
SANDBOX_IMAGE = "swebench-sandbox:latest"
COLIMA_SOCKET = ".colima/default/docker.sock"           # relative to $HOME
SANDBOX_DIR_ENV = "KAGGLE_SANDBOX_DIR"                  # swegemma looks here first for the container setup.py
OFFLINE_NETWORK = "swegemma-offline"                    # internal bridge: no route out (sandbox_patches.py note 3)
OFFLINE_SUBNET = "10.0.0.0/8"
SUBPROCESS_SANDBOX_CLASSES = frozenset({"SubprocessManager", "SubprocessSandbox"})
HARNESS_WHEEL_CACHE = "swegemma_sp_cache_v8"            # swegemma 0.2.11's tar cache folder in $TMPDIR
PYTHON_TAG = "cp313"                                    # sandbox image Python
CONTAINER_WHEEL_TMP = "/tmp/_local_wheels"

# Packages the image provides (pytest 8.4.2, pytest-timeout 2.1.0, ...): never replaced by task wheels.
KEEP_FROM_IMAGE = frozenset({"pytest", "pytest_timeout", "pluggy", "pip", "setuptools", "wheel", "packaging",
                             "iniconfig"})
# pytest plugins the harness never injects ("skip_base_pkgs"); installed after injection by sandbox_patches.
HARNESS_SKIPPED = frozenset({"pytest_httpbin", "pytest_asyncio", "pytest_xdist"})

# ---- budgets and harness settings (mirror the official getting-started notebook) ---------------------------
DEFAULT_TIMEOUT_SECONDS = 300
DEFAULT_VERIFICATION_TIMEOUT_SECONDS = 300
DEFAULT_MAX_TIME_MINUTES = 60.0
DEFAULT_MAX_TOOL_CALLS = 100
CONTEXT_CACHE = {"min_tokens": 2048, "ttl_seconds": 1800, "cache_intervals": 10}
EVENTS_COMPACTION = {"compaction_interval": 15, "overlap_size": 2, "token_threshold": COMPACTION_TOKEN_THRESHOLD,
                     "event_retention_size": 5}

# ---- calibration -------------------------------------------------------------------------------------------------
NOOP_FILENAME = "zz_calibration_noop.txt"

# ---- task-set building ------------------------------------------------------------------------------------------
TASK_SET_SEED = 0
TASK_SET_MIN_CHARS = 150                                 # statements shorter than this are mostly unguessable
EASY_MAX_LINES = 10                                      # difficulty buckets as in notebooks/01_eda.ipynb
MEDIUM_MAX_FILES = 3
MEDIUM_MAX_LINES = 60

ASYNC_SHIM_NAME = "swe_async_shim"
ASYNC_SHIM_SOURCE = '''import asyncio, inspect
import pytest


@pytest.hookimpl(tryfirst=True)
def pytest_pyfunc_call(pyfuncitem):
    if inspect.iscoroutinefunction(pyfuncitem.obj):
        asyncio.run(pyfuncitem.obj(**{a: pyfuncitem.funcargs[a] for a in pyfuncitem._fixtureinfo.argnames}))
        return True
'''

# ---- LoRA training data: the tool schemas vLLM receives (export_tool_schemas.py) ----------------------------------
LORA_DATA_DIR = DATA_DIR / "lora"
LORA_TOOLS_FILE = "tools.json"
