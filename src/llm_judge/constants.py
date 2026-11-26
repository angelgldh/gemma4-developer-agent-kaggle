"""Constants for `llm_judge` (plain Python, .venv): the headless Claude judge that labels agent traces.

Codebook contents (labels, phases, fix types) live in `codebook.py`; the judge's instructions in
`prompts/judge_instructions.md`. Everything tunable about a judge run is here.
"""

from __future__ import annotations

from pathlib import Path

from common.constants import REPO_ROOT

PACKAGE_DIR = Path(__file__).resolve().parent
INSTRUCTIONS_FILE = PACKAGE_DIR / "prompts" / "judge_instructions.md"

# ---- where results go -------------------------------------------------------------------------------------------
ANALYSIS_SUBDIR = "analysis"                  # same folder analyze_run.py writes to
JUDGE_SUBDIR = "judge"                        # <run>/analysis/judge/<id>.json (+ <id>.dossier.md with --dry-run)
REPORT_NAME = "failure_modes.md"              # <run>/analysis/failure_modes.md
JUDGE_RESULTS_DIR = REPO_ROOT / "experiments" / "judge_results"
SEED_LABELS_FILE = JUDGE_RESULTS_DIR / "seed_labels.jsonl"

# ---- the Claude CLI ---------------------------------------------------------------------------------------------
# Search order: $CLAUDE_BIN, `claude` on PATH, $CLAUDE_CODE_EXECPATH (set inside Claude Code), newest VS Code build.
CLAUDE_BIN_ENV = "CLAUDE_BIN"
CLAUDE_EXECPATH_ENV = "CLAUDE_CODE_EXECPATH"
VSCODE_CLAUDE_GLOB = "~/.vscode/extensions/anthropic.claude-code-*/resources/native-binary/claude"
# Never forwarded: with an API key the CLI bills API rates instead of the subscription (hard rule in CLAUDE.md).
FORBIDDEN_ENV = ("ANTHROPIC_API_KEY",)
FORBIDDEN_FLAGS = ("--bare",)                 # --bare authenticates only with ANTHROPIC_API_KEY
DEFAULT_MODEL = "sonnet"
ESCALATE_MODEL = "opus"                       # --escalate: re-judge low-confidence or conflicting results
DEFAULT_JOBS = 3                              # parallel calls (subscription rate limits)
CALL_TIMEOUT_SECONDS = 600
RETRIES = 1
RETRY_BACKOFF_SECONDS = 30

# ---- dossier sizes (characters) ---------------------------------------------------------------------------------
STATEMENT_CHARS = 6_000
THOUGHT_CHARS = 700
ARGS_CHARS = 900
OUTPUT_CHARS = 800
NEXT_FACT_CHARS = 120                        # each fixloop NEXT line in the facts (outputs are cut at OUTPUT_CHARS)
TIMELINE_CHARS = 60_000                       # longer timelines keep their start and end
AGENT_PATCH_CHARS = 8_000
REFERENCE_PATCH_CHARS = 8_000
TEST_PATCH_CHARS = 6_000
TEST_OUTPUT_TAIL_CHARS = 4_000

# ---- facts ------------------------------------------------------------------------------------------------------
NEAR_CAP_MARGIN = 3                           # calls within this many of the cap count as "near the cap"
