"""Constants for `utils` (plain Python, .venv): bundle validation rules, run analysis, Kaggle dataset upload.

Validation rules mirror data/HARNESS_README.md §2 (the harness's own submission checks).
"""

from __future__ import annotations

from common.constants import DATA_DIR, EXPERIMENTS_DATASET_SLUG, REGRADED_AT_PREFIX, REPO_ROOT, SUBMISSION_DATASET_SLUG

# ---- bundle validation (package.py) ------------------------------------------------------------------------------
ROOT_CONFIG_NAMES = ("agent.yaml", "agent.yml", "root_agent.yaml", "root_agent.yml")
ALLOWED_EXTENSIONS = frozenset({".yaml", ".yml", ".md", ".txt", ".py", ".json", ".safetensors"})
INCLUDE_TEXT_SUFFIXES = (".md", ".txt")
INCLUDE_YAML_SUFFIXES = (".yaml", ".yml")
MAX_TOTAL_BYTES = 3 * 1024**3
MAX_INCLUDE_DEPTH = 10
KNOWN_TOOLS = frozenset({
    "run_command", "submit_patch", "get_status", "read_file", "edit_file", "write_file",
    "get_code_neighbors", "search_similar_code", "get_code_subgraph",
})
AGENT_CLASSES = frozenset({"LlmAgent", "SequentialAgent", "ParallelAgent", "LoopAgent"})
DEFAULT_AGENT_CLASS = "LlmAgent"
# Session-state keys the harness sets. `hints` only exists when hints_text is non-empty (never in the public set).
STATE_KEYS_ALWAYS = frozenset({"problem_description"})
STATE_KEYS_SOMETIMES = frozenset({"hints"})
FORBIDDEN_GEN_FIELDS = frozenset({"tools", "system_instruction", "http_options", "safety_settings", "response_schema"})
EVAL_KEYS = frozenset({"timeout_seconds", "max_tool_calls", "max_time_minutes", "max_turns",
                       "verification_timeout_seconds"})
ADAPTER_FILES = ("adapter_config.json", "adapter_model.safetensors")
SKILL_FILE = "SKILL.md"
SKILLS_DIR = "skills"                                    # <bundle>/skills/<name>/SKILL.md (+ scripts/, references/)
SKILL_SCRIPTS_DIR = "scripts"
SKILL_NAME_PATTERN = r"^[a-z0-9]+(-[a-z0-9]+)*$"         # ADK: lowercase kebab-case; must equal the folder name
SKILL_NAME_MAX = 64
SKILL_DESCRIPTION_MAX = 1024
SKILL_SCRIPT_SUFFIXES = (".py",)                         # .sh would be a disallowed bundle file type
LOOP_MAX_ITERATIONS = 500

# warning thresholds
INSTRUCTION_WARN_TOKENS = 8_000          # instructions are resent every turn
CHARS_PER_TOKEN = 4                      # rough estimate
MAX_OUTPUT_WARN_TOKENS = 16_384          # above this, little room is left for the prompt in a 32k window
MIN_TIMEOUT_SECONDS = 240                # timeout_seconds also bounds the scoring pytest run
HIDDEN_TASKS_ESTIMATE = 120
TOTAL_BUDGET_HOURS = 12

# ---- run analysis (analyze_run.py) -------------------------------------------------------------------------------
EDIT_TOOLS = frozenset({"edit_file", "write_file"})
SKILL_LOAD_TOOLS = frozenset({"load_skill", "load_skill_resource"})
SKILL_SCRIPT_TOOL = "run_skill_script"
GRAPH_TOOLS = frozenset({"get_code_neighbors", "search_similar_code", "get_code_subgraph"})
# markers printed by the tests-first skill scripts (repro_gate.py, p2p_baseline.py, candidates.py)
REPRO_GATE_PATTERN = r"REPRO_GATE phase=(\w+) status=(\w+)"
NO_REPRO_MARKER = "decision=NO_REPRO"
P2P_BASELINE_PATTERN = r"P2P_BASELINE saved=(\d+)"
P2P_CHECK_PATTERN = r"P2P_CHECK new_failures=(\d+)"
CANDIDATE_PATTERN = r"CANDIDATE name=(\w+) applied=(\w+) repro=([\w-]+)"
PICKED_PATTERN = r"PICKED name=(\w+)"
ISSUE_PROBE_PATTERN = r"ISSUE_PROBE examples=(\d+) ran=(\d+) bug_shown=(\d+) frames=(\d+)"     # v7 issue_probe.py
ISSUE_PROBE_AFTER_PATTERN = r"ISSUE_PROBE_AFTER changed=(\d+) now_expected=(\d+) experiments=(\d+)"
ISSUE_PROBE_SCRIPT = "issue_probe.py"
FREE_TOOLS = frozenset({"get_status", "load_skill", "list_skills"})       # do not count as "the first call"
# A tool call matching any of these touched the answers or the host: the task must not count.
LEAK_PATTERNS = (r"tasks\.jsonl", r"/kaggle/input", r"test_patch", r"gold", r"/Users/", r"\.\./\.\./", r"snapshots/",
                 r"(?<!/workspace/)[\w/.-]*\.patch\b")
SHELL_EDIT_PATTERN = r"sed -i|>\s*/workspace|apply"
EXISTING_TESTS_PATTERN = r"pytest\s+\S*tests?/"
EXCERPT_CHARS = 300
OBSERVATION_CHARS = 400                                  # per field of a tool output in timelines
PYTEST_EXIT_PATTERN = r"PYTEST_EXIT=(\d+)"
TMP_CHECK_PATTERN = r"python3?\s+/tmp/\S+\.py"        # running a scratch check script (not writing it)
TIMEOUT_ERROR_PATTERN = r"timeout|timed out"
# ---- tool-call behaviour (v8 ladder): error categories of failed tool calls (run_command exit codes are results) ---
TOOL_ERROR_CATEGORIES = (               # first match wins
    ("format", r"mandatory input param|Argument '[^']*' is required"),
    ("budget", r"BudgetExceeded|budget exhausted"),
    ("harness", r"escapes workspace|protected"),
    ("content", r"old_string not found|occurs \d+ times|not found in sandbox|No such file|cannot be greater than"),
)
HEREDOC_EDIT_PATTERN = r"<<.*write_text\("        # run_command + quoted heredoc Python replace (v8r2)
RERUN_PATTERN = r"\bpython3?\b|pytest"        # check scripts / tests whose identical re-run needs an edit in between
REGRADED_DIR_NAME = "regraded"
REGRADED_AT_GLOB = f"{REGRADED_AT_PREFIX}*"     # grade_patches.py --at-minutes T writes regraded_at_<T>/
LATE_FIRST_EDIT_CALL = 12                       # Budget-Fit's "edit by call 12"; our data: later -> ~20% solved
# ---- session 2 measures (verify template, /tmp repro, before/after diff, output size, long turns) ----------------
SYNTAX_CHECK_PATTERN = r"ast\.parse|py_compile"
CHECK_RUN_PATTERN = r"pytest|unittest|python3?\s+/tmp/\S+\.py"   # a test or scratch-check run (verifies an edit)
PYTEST_COULD_NOT_RUN_EXITS = frozenset({2, 3, 4, 5})   # interrupted / internal / usage error / no tests collected
BEFORE_AFTER_PATTERN = r"git stash.*diff"           # one command: run the repro on the original and the patched code
LONG_TURN_TOKENS = 1500                             # completion tokens of one reply ("fatal long turns", Zavdi)
NEW_FILE_PATTERN = r"^new file mode"
# ---- session 3 measures (fixloop script / s3r1c commands, NEXT lines, step level for LoRA) ------------------------
FIXLOOP_SCRIPT = "fixloop.py"
FIXLOOP_SUBCOMMANDS = ("start", "repro", "verify")
CASES_RUN_PATTERN = r"python3?\s+/tmp/cases\.py"        # s3r1c: running the cases (not writing them)
CASE_LINE_PATTERN = r"CASE ([^\n:]+): [^\n]*?-> (PASS|FAIL|SHOWN)\s*$"   # last verdict on the line (now, after before)
EMPTY_ERROR_PATTERN = r"(?im)(?:failed|error|exception)[^\n:]{0,3}: ?$"   # "Failed: " with nothing after it
HARNESS_OUTPUT_CUT = 5000                                # run_command keeps the first 5,000 chars of stdout / stderr
NEXT_LINE_PATTERN = r"(?m)^NEXT: (.+)$"
FIXLOOP_VERIFY_LINE_PATTERN = r"^VERIFY #\d+: .*$"   # the summary line a fixloop verify prints first
PASS_PATTERN = r"PYTEST_EXIT=0|\(0 NEW, \d+ PRE-EXISTING\)"   # a verify that passed (or only pre-existing failures)
NEXT_OBEY_WINDOW = 3                                     # calls after a NEXT line in which the asked action must show
GOLD_FILE_PATTERN = r"^\+\+\+ b/(\S+)"
# ---- compaction: a file read again after compaction dropped the first read -----------------------------------------
SHELL_READ_PATTERN = r"""^\s*(?:cd \S+\s*&&\s*)?(?:cat|head|tail|nl|sed -n)\s+(?:[-\w,'"]+\s+)*([\w./-]+\.\w+)"""
DEFAULT_CALL_CAP = 28                                    # used when a run has no run_info.json eval_section
OBSERVATION_KEYS = ("status", "exit_code", "error", "stdout", "stderr", "content", "patch_size", "files_changed")

# ---- playground sync cell (playground_cell.py) ---------------------------------------------------------------------
PYCACHE_DIR = "__pycache__"
PLAYGROUND_BINARY_SUFFIXES = frozenset({".safetensors"})   # cannot be pasted into a cell: they come with the dataset

# ---- Kaggle dataset upload (upload_dataset.py) -------------------------------------------------------------------
DATASET_KINDS = {  # --dataset choice -> (slug, title). Titles must be 6-50 characters.
    "submission": (SUBMISSION_DATASET_SLUG, "Gemma4 Coding Agent Dec2026"),
    "experiments": (EXPERIMENTS_DATASET_SLUG, "Gemma4 Agent Experiments"),
    "lora": ("gemma4-lora-data", "Gemma4 LoRA Training Data"),   # data/lora as is (sft.jsonl, tools.json, wheels/)
}
RAW_DATASET_KINDS = frozenset({"lora"})   # uploaded from LORA_DATA_DIR without bundle validation
DEFAULT_DATASET_KIND = "submission"
DATASET_SUBTITLE = "Private agent configs for the Gemma 4 Developer Agent competition"
DATASET_LICENSE = "Apache 2.0"
DATASET_FOLDER = "submission"

# ---- v8 ladder notebook (build_ladder.py) ------------------------------------------------------------------------
LADDER_NOTEBOOK_DIR = REPO_ROOT / "kaggle_notebooks" / "ladder"
LADDER_NOTEBOOK_FILE = "ladder.ipynb"
LADDER_KERNEL_ID = "angelgldh/gemma4-agent-ladder"
LADDER_CELL_ORDER = ("install", "settings", "bundles", "setup", "vllm", "harness", "watcher", "run", "leak_audit", "summary")
LADDER_DATASET_SOURCES = frozenset({"metric/gemma-4-developer-agent-wheelhouse"})   # no experiments dataset
LADDER_SNAPSHOT_EVERY_SECONDS = 30
LADDER_SKIP_FILE = "NOTES.md"                    # experiment notes stay in the repo, not in the bundle

# ---- LoRA self-distillation (teacher_hints.py, build_sft_data.py, build_lora_notebook.py) --------------------------
LORA_TARGET_BUNDLE = REPO_ROOT / "experiments" / "variants" / "v8r5c"   # v10: the setting every example is rebuilt in
LORA_DATA_DIR = DATA_DIR / "lora"                                        # gitignored, like every output
LORA_SFT_FILE = "sft.jsonl"
LORA_MAX_PER_TASK = 1                                    # per task (task variety: ~38 samples fit in 3 h on 4x L4)
LORA_RUN_ROOTS = ("runs",)                               # under DATA_DIR: Kaggle 31B runs with a regraded/ grade
LORA_EXCLUDED_RUN_PATTERN = r"(?i)ood"                    # OOD-45 is held out: never trained on
HINTS_SECTION_PATTERN = r"\n## Hints:\n.*?(?=\n## Task Budget)"   # harness first message (build_agent_prompt)
BUDGET_LINE_PATTERNS = {                                 # harness budget lines -> rewritten with the target's caps
    "max_time_minutes": r"- Time allowance: [\d.]+ minutes",
    "max_tool_calls": r"- Tool calls allowance: \d+ calls",
    "max_turns": r"- Max loop iterations: \d+ turns",
}
BUDGET_LINE_TEMPLATES = {
    "max_time_minutes": "- Time allowance: {:.1f} minutes",
    "max_tool_calls": "- Tool calls allowance: {} calls",
    "max_turns": "- Max loop iterations: {} turns",
}
WORKSPACE_LAYOUT_HEADER = "## Workspace Layout"
CODE_TOOLS_SECTION_HEADER = "## Code Intelligence Tools"
CODE_TOOLS_SECTION = (   # harness text, shown when the graph tools are declared (v10 declares them)
    "## Code Intelligence Tools\n"
    "This repository has pre-built code graph and embedding data indexed by dotted symbol path (e.g. "
    "`pkg.module.Class.method`). Use these tools for fast, targeted navigation:\n"
    "- `search_similar_code(query)`: Find functions/classes with similar precomputed embeddings given a symbol name "
    "(e.g. `pkg.module.Class.method`, `Class.method`, or `func_name`).\n"
    "- `get_code_neighbors(node)`: Find callers and callees of a symbol node (e.g. `pkg.module.Class.method` or "
    "`Class.method`).\n"
    "- `get_code_subgraph(nodes)`: Get the induced call subgraph connecting a list of symbol nodes.\n\n"
)
TEACHER_HINT_TEMPLATE = (
    "The fix changes these files: {files}.\n"
    "After the fix, these tests must pass: {tests}."
)
TEACHER_HINT_MAX_TESTS = 8
TEACHER_HINT_WORD_PATTERN = r"(?i)\bhints?\b"            # teacher runs: a trajectory that cites the hint is dropped
ADDED_TEST_PATTERN = r"^\+\s*(?:async\s+)?def\s+(test_\w+)"
SUBMIT_TOOL = "submit_patch"

# ---- LoRA training notebook (build_lora_notebook.py, lora_cells.py) ---------------------------------------------
LORA_NOTEBOOK_DIR = REPO_ROOT / "kaggle_notebooks" / "lora_train"
LORA_NOTEBOOK_FILE = "lora_train.ipynb"
LORA_KERNEL_ID = "angelgldh/gemma4-lora-train"
LORA_DATA_DATASET = "angelgldh/gemma4-lora-data"
LORA_CELL_ORDER = ("install", "settings", "peft", "template_check", "script", "train", "bundle", "vllm", "compare",
                   "save")
LORA_TARGET_RE = r"\.(q_proj|k_proj|v_proj|o_proj|gate_proj|up_proj|down_proj)$"
LORA_EXCLUDE_RE = r"vision|audio|multi_modal|embed"
LORA_GPU_MEM = {"0": "14GiB", "1": "15.5GiB", "2": "15.5GiB", "3": "15.5GiB"}   # bf16 weights ~60 GiB
LORA_TRAIN = {   # per MODE; the template check adds 'mode' (sequence | per_turn)
    "smoke": {"seed": 0, "max_examples": 2, "max_len": 16384, "rank": 16, "alpha": 32, "dropout": 0.0, "lr": 1e-4,
              "epochs": 2, "accum": 1, "warmup": 0.05, "max_steps": 3, "max_minutes": 25, "turns_per_example": 2,
              "loss_chunk": 1024, "mlp_chunk": 0, "quant4": True, "offload_activations": False,
              "gpu_mem": LORA_GPU_MEM, "target_re": LORA_TARGET_RE, "exclude_re": LORA_EXCLUDE_RE, "compare_examples": 1},
    "full": {"seed": 0, "max_examples": None, "max_len": 16384, "rank": 16, "alpha": 32, "dropout": 0.0, "lr": 2e-4,
             "epochs": 1, "accum": 4, "warmup": 0.1, "max_steps": None, "max_minutes": 150, "turns_per_example": 4,
             "loss_chunk": 1024, "mlp_chunk": 4096, "quant4": True, "offload_activations": False,
             "gpu_mem": LORA_GPU_MEM, "target_re": LORA_TARGET_RE, "exclude_re": LORA_EXCLUDE_RE, "compare_examples": 3},
}
LORA_ADAPTER_NAME = "main_lora"
