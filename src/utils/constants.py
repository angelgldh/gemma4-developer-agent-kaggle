"""Constants for `utils` (plain Python, .venv): bundle validation rules, run analysis, Kaggle dataset upload.

Validation rules mirror data/HARNESS_README.md §2 (the harness's own submission checks).
"""

from __future__ import annotations

from common.constants import EXPERIMENTS_DATASET_SLUG, REGRADED_AT_PREFIX, REPO_ROOT, SUBMISSION_DATASET_SLUG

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
}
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
