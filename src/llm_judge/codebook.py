"""The failure-mode codebook: the fixed list of labels the judge may assign, and the fact checks that keep it honest.

Every label belongs to one phase of the agent's work and has a default `fixable_by` (the kind of change most likely to
fix it). `FACT_RULES` lists labels that the deterministic facts can confirm or contradict: a judge label that fails
its rule is reported as a conflict (the facts win), never silently changed.

Changing anything here (or the instructions file) changes `codebook_version()`, so cached judgements are redone.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass

from llm_judge.constants import INSTRUCTIONS_FILE

PHASES = ("understand", "locate", "explore", "edit", "fix", "verify", "budget", "environment", "resolved", "other")
FIX_TYPES = ("prompt", "skill", "sub_agent", "budget", "lora", "not_fixable", "none")
CONFIDENCE = ("low", "medium", "high")


@dataclass(frozen=True)
class Label:
    id: str
    phase: str
    definition: str
    fixable_by: str


CODEBOOK: tuple[Label, ...] = (
    # understand: what was asked
    Label("understand_misread_spec", "understand",
          "Misunderstood what the statement asks: targeted different behaviour than required.", "prompt"),
    Label("understand_followed_noise", "understand",
          "Acted on template noise, links, or side remarks in the statement instead of the actual request.", "prompt"),
    Label("understand_fixed_other_bug", "understand",
          "Fixed a different (real or imagined) problem than the one asked.", "prompt"),
    # locate: where to change
    Label("locate_wrong_file", "locate",
          "Changed files other than the ones the fix belongs in.", "skill"),
    Label("locate_wrong_place", "locate",
          "Right file, wrong function, branch or code path.", "skill"),
    Label("locate_never_found", "locate",
          "Never identified where to change before the budget ran out.", "skill"),
    # explore: how the search was run
    Label("explore_over_exploration", "explore",
          "Spent most of the budget reading/searching before the first edit (late first edit, budget gone).", "budget"),
    Label("explore_read_loops", "explore",
          "Re-read the same files or repeated the same commands without gaining information.", "prompt"),
    Label("explore_lost_context", "explore",
          "Forgot earlier findings (e.g. after context compaction) and redid work.", "sub_agent"),
    # edit: mechanics of changing code
    Label("edit_tool_mismatch", "edit",
          "edit_file calls failed (old_string not found / not unique) and cost calls or derailed the attempt.", "skill"),
    Label("edit_broken_syntax", "edit",
          "Introduced syntax, indentation or import errors.", "prompt"),
    Label("edit_tests_or_config", "edit",
          "Spent effort editing tests or runner config, which grading strips.", "prompt"),
    Label("edit_stray_files", "edit",
          "The patch contains unrelated new files (scratch scripts, core dumps, build artefacts).", "prompt"),
    # fix: quality of the change
    Label("fix_incomplete", "fix",
          "Right place and idea, but handles only part of the required cases.", "prompt"),
    Label("fix_wrong_detail", "fix",
          "Right idea, wrong exact detail the hidden tests check (values, names, messages, signatures).", "prompt"),
    Label("fix_broke_existing", "fix",
          "The change broke existing behaviour or existing tests.", "prompt"),
    # verify: checking the change
    Label("verify_never_tested", "verify",
          "Never ran a test or a check script on the change.", "prompt"),
    Label("verify_tests_could_not_run", "verify",
          "Tried to test, but the tests could not run (collection error, wrong command) and it did not recover.", "skill"),
    Label("verify_irrelevant_tests", "verify",
          "Ran existing tests that pass but do not exercise the change, and took that as verification.", "skill"),
    Label("verify_ignored_failure", "verify",
          "Saw failing tests caused by its change and submitted anyway.", "sub_agent"),
    Label("verify_revert_reapply", "verify",
          "Reverted and re-applied changes, oscillating between versions.", "prompt"),
    # budget / flow
    Label("budget_timeout", "budget",
          "Hit the session time limit.", "budget"),
    Label("budget_call_cap", "budget",
          "Hit the tool-call cap.", "budget"),
    Label("budget_long_thinking", "budget",
          "Very long reasoning turns consumed the time budget.", "budget"),
    Label("flow_text_only", "budget",
          "Replies without a tool call wasted turns.", "prompt"),
    Label("flow_malformed_call", "budget",
          "Tool calls with missing or misspelled arguments, to tools that do not exist, or written as plain text "
          "instead of a real call: they failed and cost calls or ended the run.",
          "prompt"),
    Label("flow_no_submit", "budget",
          "Never called submit_patch, or submitted an empty patch.", "prompt"),
    # environment: not the agent's fault
    Label("env_missing_dependency", "environment",
          "A dependency needed to run or test the code was missing in the sandbox.", "not_fixable"),
    Label("env_crash", "environment",
          "The sandbox, a tool or the interpreter crashed (segfault, harness error).", "not_fixable"),
    Label("env_task_unsolvable", "environment",
          "The hidden tests require details that cannot be inferred from the statement and code.", "not_fixable"),
    # resolved tasks (efficiency only)
    Label("resolved_clean", "resolved",
          "Resolved with a direct path: locate, edit, verify, submit.", "none"),
    Label("resolved_near_cap", "resolved",
          "Resolved, but within a few calls of the call cap or close to the time limit.", "budget"),
    Label("resolved_inefficient", "resolved",
          "Resolved after avoidable detours (loops, failed edits, re-reads).", "prompt"),
    # fallback
    Label("unclear", "other",
          "The trace does not show why the task failed.", "not_fixable"),
)

LABELS: dict[str, Label] = {label.id: label for label in CODEBOOK}
RESOLVED_LABELS = frozenset(label.id for label in CODEBOOK if label.phase == "resolved")

# label -> (fact check, what the facts say when it fails). Facts come from llm_judge.judge_traces.facts_for().
FACT_RULES: dict[str, tuple[Callable[[dict], bool], str]] = {
    "verify_never_tested": (lambda f: f["checks_after_first_edit"] == 0,
                            "the trace shows pytest runs or /tmp check scripts after the first edit"),
    # any test run counts: failures are visible without our PYTEST_EXIT marker (e.g. a bare `pytest tests/`)
    "verify_ignored_failure": (lambda f: f["pytest_calls"] > 0 or f["checks_after_first_edit"] > 0,
                               "the trace shows no test or check run"),
    "budget_timeout": (lambda f: f["timeout"], "the run did not end with a timeout"),
    "budget_call_cap": (lambda f: f["hit_call_cap"], "the call cap was not reached"),
    "flow_text_only": (lambda f: f["text_turns"] > 0, "no reply without a tool call"),
    "flow_no_submit": (lambda f: not f["submitted"] or f["empty_patch"], "a non-empty patch was submitted"),
    "edit_stray_files": (lambda f: bool(f["extra_files"]), "the patch changes no file outside the reference set"),
    "resolved_near_cap": (lambda f: f["tool_calls"] >= f["call_cap"] - f["near_cap_margin"] or f["timeout"],
                          "the run was not near the call cap"),
}


def label_ids() -> list[str]:
    return [label.id for label in CODEBOOK]


def json_schema() -> dict:
    """The judge's output format (passed to `claude -p --json-schema`)."""
    ids = label_ids()
    return {
        "type": "object",
        "properties": {
            "primary": {"type": "string", "enum": ids},
            "secondary": {"type": "array", "items": {"type": "string", "enum": ids}},
            "first_wrong_step": {"type": ["integer", "null"]},
            "evidence": {"type": "array", "items": {
                "type": "object",
                "properties": {"step": {"type": ["integer", "null"]}, "quote": {"type": "string"}},
                "required": ["step", "quote"]}},
            "confidence": {"type": "string", "enum": list(CONFIDENCE)},
            "fixable_by": {"type": "string", "enum": list(FIX_TYPES)},
            "summary": {"type": "string"},
        },
        "required": ["primary", "secondary", "first_wrong_step", "evidence", "confidence", "fixable_by", "summary"],
    }


def codebook_markdown() -> str:
    """The codebook as a table, appended to the judge's instructions."""
    rows = [f"| `{lb.id}` | {lb.phase} | {lb.definition} | {lb.fixable_by} |" for lb in CODEBOOK]
    return "| label | phase | definition | default fixable_by |\n|---|---|---|---|\n" + "\n".join(rows)


def system_prompt() -> str:
    return INSTRUCTIONS_FILE.read_text().rstrip() + "\n\n## Codebook\n\n" + codebook_markdown() + "\n"


def codebook_version() -> str:
    """Short hash of everything that defines a judgement (instructions, codebook, schema)."""
    blob = system_prompt() + json.dumps(json_schema(), sort_keys=True)
    return hashlib.sha256(blob.encode()).hexdigest()[:12]


def fact_conflicts(judgement: dict, facts: dict) -> list[str]:
    """Labels in a judgement that the facts contradict (empty when consistent)."""
    out = []
    labels = [judgement.get("primary"), *judgement.get("secondary", [])]
    for lid in labels:
        if lid in FACT_RULES:
            check, why = FACT_RULES[lid]
            if not check(facts):
                out.append(f"{lid}: {why}")
    primary = judgement.get("primary")
    if facts["resolved"] and primary not in RESOLVED_LABELS:
        out.append(f"{primary}: the task is resolved, so the primary label must be a resolved_* label")
    if not facts["resolved"] and primary in RESOLVED_LABELS:
        out.append(f"{primary}: the task is not resolved")
    unknown = [lid for lid in labels if lid not in LABELS]
    out += [f"{lid}: not in the codebook" for lid in unknown]
    return out
