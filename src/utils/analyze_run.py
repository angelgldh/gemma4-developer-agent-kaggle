"""Summarise an agent run: a Kaggle debug run (data/runs/<name>, layout debug_out/...) or a local run
(data/local_eval/runs/<name>, layout summary.csv + patches/ + task_results/), and compare two runs.

For every task it reads the ATIF trace (results/traces/trace_<id>.json), the agent patch and the task's reference
fix / hidden tests (data/tasks.jsonl), and writes:

  <run>/analysis/summary.md        one table row per task + per-task notes
  <run>/analysis/<id>.timeline.md  every agent step: thinking excerpt, tool call, output excerpt, elapsed time

Also reports behaviour metrics (ran existing tests, first edit, cap hits) and a leakage audit: any tool call that
touches the answers or the host (tasks.jsonl, /kaggle/input, *.patch outside /workspace, /Users/...) is flagged,
and that task should not count.

Usage (.venv):
    python src/utils/analyze_run.py data/runs/v1_debug
    python src/utils/analyze_run.py data/local_eval/runs/exp_A
    python src/utils/analyze_run.py --compare data/local_eval/runs/exp_A data/local_eval/runs/exp_B
    python src/utils/analyze_run.py --compare runs/v2_dev12,runs/v2_dev24new runs/v3a_dev24   # merge runs per side
    python src/utils/analyze_run.py --compare s/v4c_r1,s/v4c_r2 s/v5_r1,s/v5_r2    # repeats: per-task k/N table
    python src/utils/analyze_run.py --ladder s/runs/v8/regraded s/runs/v8r1/regraded  # v8 ladder: one column per rung
    python src/utils/analyze_run.py --compaction runs/v4a/regraded runs/v4b/regraded   # pooled compaction impact
"""

from __future__ import annotations

import csv
import json
import re
import sys
from collections import Counter
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path

from common.constants import COMPACTION_TOKEN_THRESHOLD, PUBLIC_TASKS_FILE
from common.repo_utils import RunLayout, as_bool, diff_files
from utils import constants as C

COMPARE_METRICS = ("tool_calls", "duration_seconds")


# ---- stateless helpers ---------------------------------------------------------------------------------------------
def leak_hits(calls: list[dict]) -> list[str]:
    hits = []
    for i, c in enumerate(calls, 1):
        text = json.dumps(c["args"])
        if any(re.search(pat, text) for pat in C.LEAK_PATTERNS):
            hits.append(f"#{i} {c['name']}: {short(text, 160)}")
    return hits


def call_result(call: dict) -> dict:
    """The JSON tool result of a call, from the stored observation {'content': '<json>'} ({} if not JSON)."""
    try:
        obs = json.loads(call.get("obs") or "{}")
        content = obs.get("content") if isinstance(obs, dict) else obs
        data = json.loads(content) if isinstance(content, str) else content
    except (json.JSONDecodeError, TypeError):
        return {}
    return data if isinstance(data, dict) else {}


def error_category(tool: str, result: dict) -> str | None:
    """Category of a failed tool call; run_command non-zero exits are command results, not tool errors."""
    failed = result.get("status") == "error" or bool(result.get("error"))
    if not failed:
        return None
    text = f"{result.get('error_type', '')} {result.get('error_message') or result.get('error') or ''}"
    for name, pattern in C.TOOL_ERROR_CATEGORIES:
        if re.search(pattern, text):
            return name
    return None if tool == "run_command" else "other"


def short(text: object, n: int = C.EXCERPT_CHARS) -> str:
    s = text if isinstance(text, str) else json.dumps(text, ensure_ascii=False)
    s = s.replace("\r", "")
    return s if len(s) <= n else s[:n] + f" … [{len(s)} chars]"


def parse_observation(obs: object, n: int = C.OBSERVATION_CHARS) -> str:
    """Tool outputs are JSON strings inside {'content': ...}; pull out the useful part (each field cut to n chars)."""
    content = obs.get("content") if isinstance(obs, dict) else obs
    try:
        data = json.loads(content) if isinstance(content, str) else content
    except (json.JSONDecodeError, TypeError):
        return short(content, n)
    if isinstance(data, dict):
        parts = [f"{key}={short(data[key], n)}" for key in C.OBSERVATION_KEYS if data.get(key) not in ("", None)]
        return " | ".join(parts) or short(data, n)
    return short(data, n)


# ---- one trace -------------------------------------------------------------------------------------------------
@dataclass
class TraceSummary:
    """Behaviour of one agent run on one task, extracted from its ATIF trace."""

    calls: list[dict]
    timeline: list[str]
    final_message: str = ""
    tokens: int | None = None
    text_turns: int = 0             # model replies without a tool call (excluding the final answer)
    end_seconds: float | None = None  # elapsed time of the last agent step (tool call or text)
    turns: list[tuple[int, int]] = field(default_factory=list)  # (prompt, completion) tokens of each model reply
    turn_times: list[float | None] = field(default_factory=list)  # elapsed seconds of each reply in `turns`

    @classmethod
    def from_file(cls, path: Path) -> TraceSummary:
        t = json.loads(Path(path).read_text())
        steps = t.get("steps", [])
        calls, timeline = [], []
        # One model reply is logged as several events (thinking, text, tool call) with the same elapsed_s.
        replies: dict[object, bool] = {}   # reply key -> has a tool call (or is the final answer)
        turns: dict[object, tuple[int, int]] = {}
        for i, s in enumerate(steps):
            if s.get("source") != "agent":
                continue
            elapsed = (s.get("extra") or {}).get("elapsed_s")
            msg = s.get("message") or ""
            tcs = s.get("tool_calls") or []
            obs = s.get("observation")
            key = elapsed if elapsed is not None else f"step{i}"
            replies[key] = replies.get(key, False) or bool(tcs) or (s.get("extra") or {}).get("event_type") == "final"
            m = s.get("metrics") or {}
            if m:
                turns[key] = (int(m.get("prompt_tokens") or 0), int(m.get("completion_tokens") or 0))
            if not tcs:
                timeline.append(f"- **t={elapsed:.0f}s** (text) {short(msg, 400)}" if elapsed else f"- (text) {short(msg, 400)}")
                continue
            for tc in tcs:
                calls.append({"name": tc.get("function_name"), "args": tc.get("arguments") or {}, "t": elapsed,
                              "obs": json.dumps(obs) if obs is not None else ""})
                timeline.append(
                    f"- **#{len(calls)} t={elapsed:.0f}s `{tc.get('function_name')}`** {short(tc.get('arguments'), 350)}\n"
                    f"  - thought: {short(msg, 250)}\n"
                    f"  - output: {parse_observation(obs)}"
                )
        final = next((s.get("message") for s in reversed(steps) if (s.get("extra") or {}).get("event_type") == "final"), "")
        text_turns = sum(not acted for acted in replies.values())
        times = [(s.get("extra") or {}).get("elapsed_s") for s in steps if s.get("source") == "agent"]
        end = max((x for x in times if x is not None), default=None)
        return cls(calls, timeline, final, (t.get("final_metrics") or {}).get("total_tokens"), text_turns, end,
                   list(turns.values()), [k if isinstance(k, (int, float)) else None for k in turns])

    @property
    def n_calls(self) -> int:
        return len(self.calls)

    @cached_property
    def tools(self) -> list[str]:
        return [c["name"] for c in self.calls]

    @cached_property
    def leaks(self) -> list[str]:
        return leak_hits(self.calls)

    @property
    def first_edit_call(self) -> int | None:
        """First edit attempt: an edit tool, or a shell edit (sed -i, > /workspace, heredoc Python replace)."""
        return next((i + 1 for i, c in enumerate(self.calls) if c["name"] in C.EDIT_TOOLS or (
            c["name"] == "run_command" and (re.search(C.SHELL_EDIT_PATTERN, str(c["args"]))
                                            or re.search(C.HEREDOC_EDIT_PATTERN, str(c["args"].get("command", "")), re.S)))),
                    None)

    @property
    def pytest_calls(self) -> list[int]:
        """1-based calls that ran pytest: a run_command naming it, or a fixloop verify."""
        verifies = {i for i, sub in self.fixloop if sub == "verify"}
        return [i + 1 for i, c in enumerate(self.calls)
                if (c["name"] == "run_command" and "pytest" in str(c["args"])) or i in verifies]

    @property
    def ran_existing_tests(self) -> bool:
        return any(c["name"] == "run_command" and re.search(C.EXISTING_TESTS_PATTERN, str(c["args"])) for c in self.calls)

    @property
    def submitted(self) -> bool:
        return "submit_patch" in self.tools

    @property
    def calls_before_first_edit(self) -> int:
        return (self.first_edit_call or self.n_calls + 1) - 1

    @property
    def tmp_checks(self) -> int:
        return sum(c["name"] == "run_command" and bool(re.search(C.TMP_CHECK_PATTERN, str(c["args"]))) for c in self.calls)

    @property
    def pytest_exits_seen(self) -> list[int]:
        """PYTEST_EXIT codes printed by run_command, plus each fixloop verify's own VERIFY line (not its notes echo)."""
        exits = [int(m) for c in self.calls if c["name"] == "run_command" for m in re.findall(C.PYTEST_EXIT_PATTERN, c["obs"])]
        for i, sub in self.fixloop:
            line = re.search(C.FIXLOOP_VERIFY_LINE_PATTERN, self.output_text(i), re.M) if sub == "verify" else None
            exits += [int(m) for m in re.findall(C.PYTEST_EXIT_PATTERN, line.group(0))] if line else []
        return exits

    @property
    def saw_failing_tests(self) -> bool:
        return any(code != 0 for code in self.pytest_exits_seen)

    @property
    def first_edit_seconds(self) -> float | None:
        """Elapsed seconds at the first edit (time is the binding budget once the call cap is generous)."""
        return self.calls[self.first_edit_call - 1]["t"] if self.first_edit_call else None

    @property
    def skills_loaded(self) -> list[str]:
        """Skills the agent loaded, in first-load order (each once)."""
        names = [str((c["args"] or {}).get("skill_name") or "") for c in self.calls if c["name"] in C.SKILL_LOAD_TOOLS]
        return list(dict.fromkeys(n for n in names if n))

    @property
    def skill_script_calls(self) -> int:
        return sum(c["name"] == C.SKILL_SCRIPT_TOOL for c in self.calls)

    # ---- tool-call behaviour (v8 ladder) ---------------------------------------------------------------------
    @cached_property
    def results(self) -> list[dict]:
        """The parsed tool result of each call ({} when it is not JSON)."""
        return [call_result(c) for c in self.calls]

    @cached_property
    def error_kinds(self) -> list[str | None]:
        """Per call: the category of a failed tool call (format / budget / harness / content / other), else None."""
        return [error_category(c["name"], r) for c, r in zip(self.calls, self.results, strict=True)]

    @property
    def error_categories(self) -> dict[str, int]:
        return dict(Counter(k for k in self.error_kinds if k))

    @property
    def malformed_calls(self) -> dict[str, int]:
        return dict(Counter(c["name"] for c, k in zip(self.calls, self.error_kinds, strict=True) if k == "format"))

    @cached_property
    def _keys(self) -> list[str]:
        return [c["name"] + json.dumps(c["args"], sort_keys=True) for c in self.calls]

    @cached_property
    def successful_edits(self) -> list[int]:
        """Indices of calls that changed source: edit_file / write_file that succeeded, heredoc or shell edits."""
        out = []
        for i, (c, r, k) in enumerate(zip(self.calls, self.results, self.error_kinds, strict=True)):
            if k:
                continue
            cmd = str(c["args"].get("command", "")) if c["name"] == "run_command" else ""
            if c["name"] in C.EDIT_TOOLS or re.search(C.HEREDOC_EDIT_PATTERN, cmd, re.S) or re.search(C.SHELL_EDIT_PATTERN, cmd):
                if c["name"] != "run_command" or r.get("exit_code", 0) in (0, None):
                    out.append(i)
        return out

    @property
    def edits(self) -> dict[str, int]:
        ok = [i for i in self.successful_edits if self.calls[i]["name"] == "edit_file"]
        return {"edit_file_ok": len(ok),
                "edit_file_failed": sum(c["name"] == "edit_file" for c in self.calls) - len(ok),
                "heredoc": sum(c["name"] == "run_command" and bool(re.search(C.HEREDOC_EDIT_PATTERN, str(c["args"].get("command", "")), re.S))
                               for c in self.calls)}

    @property
    def first_successful_edit_call(self) -> int | None:
        return self.successful_edits[0] + 1 if self.successful_edits else None

    @property
    def first_successful_edit_seconds(self) -> float | None:
        return self.calls[self.successful_edits[0]]["t"] if self.successful_edits else None

    @cached_property
    def _repeat_after_error(self) -> set[int]:
        failed = set()
        out = set()
        for i, (key, k) in enumerate(zip(self._keys, self.error_kinds, strict=True)):
            if key in failed:
                out.add(i)
            if k:
                failed.add(key)
        return out

    @property
    def repeat_after_error(self) -> int:
        return len(self._repeat_after_error)

    @cached_property
    def _reruns(self) -> set[int]:
        last: dict[str, int] = {}
        out = set()
        edits_so_far = 0
        edit_set = set(self.successful_edits)
        for i, c in enumerate(self.calls):
            if i in edit_set:
                edits_so_far += 1
                continue
            cmd = str(c["args"].get("command", "")) if c["name"] == "run_command" else ""
            if cmd and re.search(C.RERUN_PATTERN, cmd):
                if cmd in last and last[cmd] == edits_so_far:
                    out.add(i)
                last[cmd] = edits_so_far
        return out

    @property
    def reruns_without_edit(self) -> int:
        return len(self._reruns)

    @cached_property
    def _rereads(self) -> set[int]:
        seen, out = set(), set()
        for i, (c, key) in enumerate(zip(self.calls, self._keys, strict=True)):
            if c["name"] == "read_file":
                if key in seen:
                    out.add(i)
                seen.add(key)
        return out

    @property
    def rereads(self) -> int:
        return len(self._rereads)

    @property
    def submits(self) -> int:
        return sum(c["name"] == "submit_patch" for c in self.calls)

    @cached_property
    def _repeat_submits(self) -> set[int]:
        idx = [i for i, c in enumerate(self.calls) if c["name"] == "submit_patch"]
        return set(idx[1:])

    @property
    def seconds_after_first_submit(self) -> float | None:
        idx = next((i for i, c in enumerate(self.calls) if c["name"] == "submit_patch"), None)
        if idx is None or self.end_seconds is None or self.calls[idx]["t"] is None:
            return None
        return self.end_seconds - self.calls[idx]["t"]

    @property
    def wasted_calls(self) -> int:
        """Failed tool calls, re-reads, identical re-runs without an edit, and repeat submits (each call once)."""
        failed = {i for i, k in enumerate(self.error_kinds) if k}
        return len(failed | self._rereads | self._reruns | self._repeat_submits)

    # ---- session 2: verify template, /tmp repro, before/after diff, output size, long turns ---------------------
    def _commands(self, pattern: str, flags: int = 0) -> list[int]:
        return [i for i, c in enumerate(self.calls)
                if c["name"] == "run_command" and re.search(pattern, str(c["args"].get("command", "")), flags)]

    @property
    def tested_after_last_edit(self) -> bool:
        """A test or scratch-check run (or a fixloop repro / verify) after the last successful edit."""
        if not self.successful_edits:
            return False
        last = self.successful_edits[-1]
        checks = self._commands(C.CHECK_RUN_PATTERN) + [i for i, sub in self.fixloop if sub in ("repro", "verify")]
        return any(i > last for i in checks)

    @property
    def syntax_checks(self) -> int:
        return len(self._commands(C.SYNTAX_CHECK_PATTERN)) + sum(sub == "verify" for _, sub in self.fixloop)

    # ---- session 3: fixloop / cases / NEXT / step level ----------------------------------------------------------
    def output_text(self, i: int) -> str:
        r = self.results[i]
        return f"{r.get('stdout') or ''}\n{r.get('stderr') or ''}" if r else self.calls[i]["obs"]

    @cached_property
    def fixloop(self) -> list[tuple[int, str]]:
        """(call index, subcommand) of every fixloop.py run."""
        out = []
        for i, c in enumerate(self.calls):
            if c["name"] != C.SKILL_SCRIPT_TOOL or C.FIXLOOP_SCRIPT not in str(c["args"].get("file_path", "")):
                continue
            args = c["args"].get("args")
            first = args[0] if isinstance(args, list) and args else next(iter(args.values()), "") if isinstance(
                args, dict) and args else ""
            out.append((i, str(first) if str(first) in C.FIXLOOP_SUBCOMMANDS else "other"))
        return out

    @property
    def fixloop_counts(self) -> Counter:
        return Counter(sub for _, sub in self.fixloop)

    @cached_property
    def case_verdicts(self) -> list[tuple[int, str, str]]:
        """(call index, case label, verdict) from fixloop outputs and s3r1c cases runs."""
        runs = {i for i, sub in self.fixloop if sub in ("repro", "verify")} | set(self._commands(C.CASES_RUN_PATTERN))
        return [(i, m.group(1), m.group(2)) for i in sorted(runs)
                for m in re.finditer(C.CASE_LINE_PATTERN, self.output_text(i), re.M)]

    @property
    def case_fail_before_edit(self) -> bool:
        first = self.successful_edits[0] if self.successful_edits else len(self.calls)
        return any(i < first and v == "FAIL" for i, _, v in self.case_verdicts)

    @property
    def empty_error_outputs(self) -> int:
        return sum(bool(re.search(C.EMPTY_ERROR_PATTERN, self.output_text(i)))
                   for i, c in enumerate(self.calls) if c["name"] in ("run_command", C.SKILL_SCRIPT_TOOL))

    @property
    def cut_outputs(self) -> int:
        return sum(max(len(r.get("stdout") or ""), len(r.get("stderr") or "")) >= C.HARNESS_OUTPUT_CUT
                   for r in self.results)

    def _next_obeyed(self, i: int, text: str) -> bool | None:
        """Did one of the next NEXT_OBEY_WINDOW calls do what the NEXT line asked? None: not a checkable request."""
        later = range(i + 1, min(len(self.calls), i + 1 + C.NEXT_OBEY_WINDOW))
        edits = set(self.successful_edits)
        sub = {j: s for j, s in self.fixloop}
        if "submit_patch" in text or "stop repairing" in text:
            return any(self.calls[j]["name"] == "submit_patch" for j in later)
        if "fix " in text or "edit" in text or "low promise" in text:
            return any(j in edits or self.calls[j]["name"] == "submit_patch" for j in later)
        if "run verify" in text or "verify again" in text:
            return any(sub.get(j) == "verify" for j in later)
        if "run repro" in text or text.startswith("read "):
            return any(self.calls[j]["name"] in ("read_file", "run_command") or sub.get(j) == "repro" for j in later)
        return None

    @cached_property
    def next_lines(self) -> list[tuple[int, str, bool | None]]:
        out = []
        for i, _ in self.fixloop:
            m = re.search(C.NEXT_LINE_PATTERN, self.output_text(i))
            if m:
                out.append((i, m.group(1), self._next_obeyed(i, m.group(1))))
        return out

    @property
    def seconds_after_first_pass(self) -> float | None:
        """Time from the first passing verify to the end of the run (time spent after the fix was shown to work)."""
        first = next((i for i, c in enumerate(self.calls) if c["name"] in ("run_command", C.SKILL_SCRIPT_TOOL)
                      and re.search(C.PASS_PATTERN, self.output_text(i))), None)
        if first is None or self.end_seconds is None or self.calls[first]["t"] is None:
            return None
        return round(self.end_seconds - self.calls[first]["t"], 1)

    @property
    def repaired_after_failure(self) -> bool:
        """A failing verify (PYTEST_EXIT=1 / NEW failures) followed later by a passing one."""
        outs = [self.output_text(i) for i, c in enumerate(self.calls) if c["name"] in ("run_command", C.SKILL_SCRIPT_TOOL)]
        fail = next((k for k, o in enumerate(outs) if re.search(r"PYTEST_EXIT=1", o) and not re.search(C.PASS_PATTERN, o)),
                    None)
        return fail is not None and any(re.search(C.PASS_PATTERN, o) for o in outs[fail + 1:])

    def _edited_file(self, i: int) -> str:
        c = self.calls[i]
        if c["name"] in C.EDIT_TOOLS:
            return str(c["args"].get("filepath") or c["args"].get("file_path") or c["args"].get("path") or "")
        m = re.search(r"""Path\(\s*["']([^"']+)["']""", str(c["args"].get("command", "")))
        return m.group(1) if m else str(c["args"].get("command", ""))

    def gold_steps(self, gold_files: list[str]) -> dict[str, bool]:
        """Step-level checks against the reference patch's files (for choosing LoRA targets)."""
        def mentions(i: int) -> bool:
            return any(g in json.dumps(self.calls[i]["args"]) for g in gold_files)
        first = self.successful_edits[0] if self.successful_edits else len(self.calls)
        return {
            "read a gold file before the first edit": any(mentions(i) for i in range(first)
                                                          if self.calls[i]["name"] in ("read_file", "run_command")),
            "first edit in a gold file": bool(self.successful_edits) and any(
                g in self._edited_file(self.successful_edits[0]) for g in gold_files),
        }

    @property
    def pytest_could_not_run(self) -> int:
        return sum(code in C.PYTEST_COULD_NOT_RUN_EXITS for code in self.pytest_exits_seen)

    @property
    def tmp_runs_before_first_edit(self) -> int:
        first = self.successful_edits[0] if self.successful_edits else len(self.calls)
        return sum(i < first for i in self._commands(C.TMP_CHECK_PATTERN))

    @property
    def before_after_diffs(self) -> int:
        return len(self._commands(C.BEFORE_AFTER_PATTERN, re.S))

    @property
    def mean_output_chars(self) -> float:
        return sum(len(c["obs"]) for c in self.calls) / max(1, len(self.calls))

    @property
    def long_turns(self) -> int:
        return sum(comp > C.LONG_TURN_TOKENS for _, comp in self.turns)

    @property
    def max_prompt_tokens(self) -> int:
        return max((p for p, _ in self.turns), default=0)

    # ---- compaction: at COMPACTION_TOKEN_THRESHOLD prompt tokens ADK summarises older events from their text only --
    @cached_property
    def compaction_times(self) -> list[float]:
        """Elapsed seconds of each reply whose prompt was compacted: smaller than the previous prompt, which had
        reached the threshold (prompts otherwise only grow)."""
        out = []
        for i in range(1, len(self.turns)):
            prev, cur = self.turns[i - 1][0], self.turns[i][0]
            if prev >= COMPACTION_TOKEN_THRESHOLD and cur < prev and self.turn_times[i] is not None:
                out.append(self.turn_times[i])
        return out

    @property
    def compactions(self) -> int:
        return len(self.compaction_times)

    @cached_property
    def _after_compaction(self) -> list[bool]:
        first = self.compaction_times[0] if self.compaction_times else None
        return [first is not None and c["t"] is not None and c["t"] >= first for c in self.calls]

    @property
    def first_compaction_call(self) -> int | None:
        """1-based index of the first call made from a compacted prompt."""
        return next((i + 1 for i, after in enumerate(self._after_compaction) if after), None)

    @property
    def edited_before_compaction(self) -> bool:
        return any(not self._after_compaction[i] for i in self.successful_edits)

    @staticmethod
    def _read_path(call: dict) -> str | None:
        if call["name"] == "read_file":
            return str(call["args"].get("filepath") or call["args"].get("path") or "") or None
        if call["name"] == "run_command":
            m = re.match(C.SHELL_READ_PATTERN, str(call["args"].get("command", "")))
            return m.group(1) if m else None
        return None

    @property
    def lost_rereads(self) -> int:
        """Reads after the first compaction of a file already read before it (the earlier read was dropped)."""
        before = {p for c, after in zip(self.calls, self._after_compaction, strict=True)
                  if not after and (p := self._read_path(c))}
        return sum(after and self._read_path(c) in before
                   for c, after in zip(self.calls, self._after_compaction, strict=True))

    @property
    def compaction_phases(self) -> tuple[dict[str, int], dict[str, int]]:
        """Call counts before and after the first compaction (the same task on both sides: difficulty cancels)."""
        phases = ({}, {})
        for i, (c, kind, after) in enumerate(zip(self.calls, self.error_kinds, self._after_compaction, strict=True)):
            d = phases[after]
            d["calls"] = d.get("calls", 0) + 1
            d["failed calls"] = d.get("failed calls", 0) + bool(kind)
            d["content errors"] = d.get("content errors", 0) + (kind == "content")
            d["edit_file calls"] = d.get("edit_file calls", 0) + (c["name"] == "edit_file")
            d["edit_file failed"] = d.get("edit_file failed", 0) + (c["name"] == "edit_file" and bool(kind))
            d["repeat after error"] = d.get("repeat after error", 0) + (i in self._repeat_after_error)
        keys = ("calls", "failed calls", "content errors", "edit_file calls", "edit_file failed", "repeat after error")
        return tuple({k: d.get(k, 0) for k in keys} for d in phases)

    @property
    def tool_counts(self) -> Counter:
        return Counter(c["name"] for c in self.calls)

    @property
    def graph_calls(self) -> int:
        return sum(c["name"] in C.GRAPH_TOOLS for c in self.calls)

    # ---- tests-first routine (markers printed by the skill scripts) --------------------------------------------
    def _markers(self, pattern: str) -> list[tuple[str, ...]]:
        return [m.groups() for c in self.calls for m in re.finditer(pattern, c["obs"])]

    @property
    def repro_gates(self) -> list[tuple[str, str]]:
        return self._markers(C.REPRO_GATE_PATTERN)

    @property
    def reproduced(self) -> bool:
        return ("before", "FAILS_AS_EXPECTED") in self.repro_gates

    @property
    def repro_fixed(self) -> bool:
        return ("after", "FIXED") in self.repro_gates

    @property
    def no_repro(self) -> bool:
        return any(C.NO_REPRO_MARKER in c["obs"] for c in self.calls)

    @property
    def p2p_baseline_saved(self) -> bool:
        return bool(self._markers(C.P2P_BASELINE_PATTERN))

    @property
    def p2p_new_failures(self) -> list[int]:
        return [int(g[0]) for g in self._markers(C.P2P_CHECK_PATTERN)]

    @property
    def candidates(self) -> list[tuple[str, str, str]]:
        return self._markers(C.CANDIDATE_PATTERN)

    @property
    def picked(self) -> str | None:
        found = self._markers(C.PICKED_PATTERN)
        return found[-1][0] if found else None

    # ---- v7: the issue's own examples run first (issue_probe.py) ---------------------------------------------------
    @property
    def issue_probe(self) -> dict[str, int] | None:
        """The first ISSUE_PROBE result: examples found, run, showing the bug, repo traceback frames."""
        found = self._markers(C.ISSUE_PROBE_PATTERN)
        return dict(zip(("examples", "ran", "bug_shown", "frames"), map(int, found[0]), strict=True)) if found else None

    @property
    def probe_first(self) -> bool:
        """Use check: the first real tool call ran issue_probe.py."""
        first = next((c for c in self.calls if c["name"] not in C.FREE_TOOLS), None)
        return bool(first and str(first["args"].get("file_path", "")).endswith(C.ISSUE_PROBE_SCRIPT))

    @property
    def probe_after(self) -> dict[str, int] | None:
        """The last re-run of the experiments after an edit."""
        found = self._markers(C.ISSUE_PROBE_AFTER_PATTERN)
        return dict(zip(("changed", "now_expected", "experiments"), map(int, found[-1]), strict=True)) if found else None


# ---- one run / two runs -------------------------------------------------------------------------------------------
@dataclass
class Comparison:
    name_a: str
    name_b: str
    common: list[str]
    resolved_a: float          # mean solves per repeat (= the plain count when every task ran once)
    resolved_b: float
    wins: list[str]            # tasks B solves more often than A
    losses: list[str]
    both: list[str]            # tasks both solve equally often (and at least once)
    mean_a: dict[str, float] = field(default_factory=dict)
    mean_b: dict[str, float] = field(default_factory=dict)
    behaviour_a: dict[str, object] = field(default_factory=dict)
    behaviour_b: dict[str, object] = field(default_factory=dict)
    solves_a: dict[str, tuple[int, int]] = field(default_factory=dict)   # task -> (times solved, times run)
    solves_b: dict[str, tuple[int, int]] = field(default_factory=dict)

    @property
    def has_repeats(self) -> bool:
        return any(n > 1 for n in [n for _, n in self.solves_a.values()] + [n for _, n in self.solves_b.values()])

    def render(self) -> str:
        lines = [f"# Compare A={self.name_a}  B={self.name_b}  ({len(self.common)} common tasks)\n",
                 f"A resolved {self.resolved_a:g} | B resolved {self.resolved_b:g} | both {len(self.both)}"
                 + (" (mean solves per repeat)" if self.has_repeats else ""),
                 f"B wins ({len(self.wins)}): {', '.join(self.wins) or '-'}",
                 f"B losses ({len(self.losses)}): {', '.join(self.losses) or '-'}"]
        lines += [f"mean {k}: A {self.mean_a[k]:.1f} | B {self.mean_b[k]:.1f}" for k in COMPARE_METRICS]
        if self.has_repeats:
            lines += ["\nPer-task solves (k/N = solved k of N runs):", "| task | A k/N | B k/N |", "|---|---|---|"]
            lines += [f"| {t} | {'/'.join(map(str, self.solves_a[t]))} | {'/'.join(map(str, self.solves_b[t]))} |"
                      for t in self.common]
        if self.behaviour_a:
            lines += ["\nBehaviour (A | B):"] + [f"  {k}: {self.behaviour_a[k]} | {self.behaviour_b.get(k, '-')}"
                                                for k in self.behaviour_a]
        lines.append("\nNote: with temperature 1.0 two runs of the same config differ by a few tasks; treat small gaps as noise.")
        return "\n".join(lines)


def _is_resolved(row: dict) -> bool:
    return as_bool(row.get("resolved"))


def _mean(rows: list[dict], key: str) -> float:
    vals = [float(r[key]) for r in rows if r.get(key) not in ("", None)]
    return sum(vals) / max(1, len(vals))


class RunAnalysis:
    """One run folder (Kaggle debug layout or local layout)."""

    def __init__(self, run: Path, tasks_file: Path = PUBLIC_TASKS_FILE) -> None:
        self.layout = RunLayout.of(run)
        self.run = self.layout.run
        self.tasks_file = tasks_file
        self.summary_csv = self.layout.summary_csv
        self.patches_dir = self.layout.patches_dir

    def rows(self) -> list[dict]:
        return list(csv.DictReader(open(self.summary_csv)))

    def trace_path(self, task_id: str) -> Path:
        """Traces live in the run folder; a regraded/ (or regraded_at_<T>/) folder only holds grades."""
        if self.run.name == C.REGRADED_DIR_NAME or self.run.name.startswith(C.REGRADED_AT_GLOB.rstrip("*")):
            return RunLayout.of(self.run.parent).trace(task_id)
        return self.layout.trace(task_id)

    def patch_text(self, task_id: str) -> str:
        """The run's final patch for a task (a regraded/ folder reads its parent run's patches)."""
        regraded = self.run.name == C.REGRADED_DIR_NAME or self.run.name.startswith(C.REGRADED_AT_GLOB.rstrip("*"))
        layout = RunLayout.of(self.run.parent) if regraded else self.layout
        f = layout.patches_dir / f"{task_id}.patch"
        return f.read_text() if f.exists() else ""

    def call_cap(self) -> int:
        info = self.run / "run_info.json"
        ev = json.loads(info.read_text()).get("eval_section", {}) if info.exists() else {}
        return int(ev.get("max_tool_calls", C.DEFAULT_CALL_CAP))

    def behaviour(self, ids: list[str]) -> dict[str, object]:
        """Counts over `ids` (tasks of this run): the targets of the Phase 3 decision rule."""
        rows = {r["instance_id"]: r for r in self.rows() if r["instance_id"] in ids}
        cap = self.call_cap()
        by_id = {t: TraceSummary.from_file(self.trace_path(t)) for t in rows if self.trace_path(t).exists()}
        traces = list(by_id.values())
        out: dict[str, object] = {
            "tasks": len(rows),
            "hit call cap": sum(int(float(r.get("tool_calls") or 0)) >= cap for r in rows.values()),
            "timeouts": sum(bool(re.search(C.TIMEOUT_ERROR_PATTERN, r.get("error") or "", re.I)) for r in rows.values()),
            "empty patches": sum(str(r.get("patch_chars")) in ("0", "") for r in rows.values() if "patch_chars" in r),
        }
        if traces:
            out.update({
                "text-only turns": sum(t.text_turns for t in traces),
                "mean calls before first edit": round(sum(t.calls_before_first_edit for t in traces) / len(traces), 1),
                "tasks with a /tmp check": sum(t.tmp_checks > 0 for t in traces),
                "tasks that ran pytest": sum(bool(t.pytest_calls) for t in traces),
                "tasks that saw failing tests": sum(t.saw_failing_tests for t in traces),
                "tasks that loaded a skill": sum(bool(t.skills_loaded) for t in traces),
                "mean skills loaded": round(sum(len(t.skills_loaded) for t in traces) / len(traces), 1),
                "tasks that ran a skill script": sum(t.skill_script_calls > 0 for t in traces),
                "tasks using graph tools": sum(t.graph_calls > 0 for t in traces),
            })
            no_repro = [t for t, tr in by_id.items() if tr.no_repro]
            out.update({
                "tasks that reproduced the issue": sum(tr.reproduced for tr in traces),
                "tasks NO_REPRO": len(no_repro),
                "resolved among NO_REPRO": sum(_is_resolved(rows[t]) for t in no_repro),
                "tasks with repro FIXED": sum(tr.repro_fixed for tr in traces),
                "tasks with a P2P baseline": sum(tr.p2p_baseline_saved for tr in traces),
                "tasks where P2P caught a regression": sum(any(n > 0 for n in tr.p2p_new_failures) for tr in traces),
                "tasks that tried candidates": sum(bool(tr.candidates) for tr in traces),
            })
            probed = [tr for tr in traces if tr.issue_probe]
            out.update({
                "tasks that ran issue_probe": len(probed),
                "tasks with issue_probe as first call": sum(tr.probe_first for tr in traces),
                "tasks with a runnable issue example": sum(tr.issue_probe["examples"] > 0 for tr in probed),
                "tasks where an example showed the bug": sum(tr.issue_probe["bug_shown"] > 0 for tr in probed),
                "tasks that re-ran the examples after an edit": sum(tr.probe_after is not None for tr in traces),
                "tasks where an example now matches": sum(bool(tr.probe_after and tr.probe_after["now_expected"])
                                                          for tr in traces),
            })
            n = len(traces)
            calls = sum(t.n_calls for t in traces)
            cats = Counter()
            for t in traces:
                cats.update(t.error_categories)
            ed = [t.edits for t in traces]
            ef_total = sum(e["edit_file_ok"] + e["edit_file_failed"] for e in ed)
            after = [t.seconds_after_first_submit for t in traces if t.seconds_after_first_submit is not None]
            out.update({
                "malformed calls per task": round(sum(sum(t.malformed_calls.values()) for t in traces) / n, 2),
                "wasted call share": round(sum(t.wasted_calls for t in traces) / max(1, calls), 2),
                "repeat after error per task": round(sum(t.repeat_after_error for t in traces) / n, 2),
                "re-runs without an edit per task": round(sum(t.reruns_without_edit for t in traces) / n, 2),
                "re-reads per task": round(sum(t.rereads for t in traces) / n, 2),
                "repeat submits per task": round(sum(max(0, t.submits - 1) for t in traces) / n, 2),
                "mean seconds after first submit": round(sum(after) / len(after), 1) if after else 0.0,
                "heredoc edits per task": round(sum(e["heredoc"] for e in ed) / n, 2),
                "edit_file failure rate": round(sum(e["edit_file_failed"] for e in ed) / ef_total, 2) if ef_total else 0.0,
                "tasks without a successful edit": sum(t.first_successful_edit_call is None for t in traces),
                "tasks first edit after call 12": sum((t.first_successful_edit_call or 0) > C.LATE_FIRST_EDIT_CALL for t in traces),
                "write_file calls": sum(t.tool_counts["write_file"] for t in traces),
                **{f"{k} errors per task": round(cats[k] / n, 2) for k in ("format", "harness", "content", "budget")},
            })
            out.update({
                "tasks tested after the last edit": sum(t.tested_after_last_edit for t in traces),
                "tasks with a syntax check": sum(t.syntax_checks > 0 for t in traces),
                "pytest could-not-run exits per task": round(sum(t.pytest_could_not_run for t in traces) / n, 2),
                "tasks with a /tmp run before the first edit": sum(t.tmp_runs_before_first_edit > 0 for t in traces),
                "tasks with a before/after diff": sum(t.before_after_diffs > 0 for t in traces),
                "mean tool output chars": round(sum(t.mean_output_chars for t in traces) / n),
                "long turns per task": round(sum(t.long_turns for t in traces) / n, 2),
                "mean max prompt tokens": round(sum(t.max_prompt_tokens for t in traces) / n),
                "new files in patches": sum(len(re.findall(C.NEW_FILE_PATTERN, self.patch_text(tid), re.M))
                                            for tid in by_id),
            })
            compacted = [t for t in traces if t.compactions]
            out.update({
                "tasks that compacted": len(compacted),
                "mean first compaction call": round(sum(firsts) / len(firsts), 1) if (firsts := [
                    t.first_compaction_call for t in compacted if t.first_compaction_call]) else 0,
                "compacted tasks with an edit before it": sum(t.edited_before_compaction for t in compacted),
                "lost re-reads per task": round(sum(t.lost_rereads for t in traces) / n, 2),
            })
            edits = [t.first_edit_seconds for t in traces if t.first_edit_seconds is not None]
            if edits:
                out["mean seconds to first edit"] = round(sum(edits) / len(edits), 1)
            out.update(self._session3_behaviour(by_id))
        return out

    def gold_files(self) -> dict[str, list[str]]:
        if not self.tasks_file.exists():
            return {}
        return {t["instance_id"]: re.findall(C.GOLD_FILE_PATTERN, t.get("patch", ""), re.M)
                for t in map(json.loads, self.tasks_file.read_text().splitlines()) if t}

    def _session3_behaviour(self, by_id: dict[str, TraceSummary]) -> dict[str, object]:
        traces = list(by_id.values())
        n = len(traces)
        nexts = [x for t in traces for x in t.next_lines]
        checkable = [ok for _, _, ok in nexts if ok is not None]
        after = [t.seconds_after_first_pass for t in traces if t.seconds_after_first_pass is not None]
        ends = [t.end_seconds for t in traces if t.end_seconds is not None]
        gold = self.gold_files()
        steps = [t.gold_steps(gold[tid]) for tid, t in by_id.items() if gold.get(tid)]
        out: dict[str, object] = {
            **{f"tasks that ran fixloop {s}": sum(t.fixloop_counts[s] > 0 for t in traces) for s in C.FIXLOOP_SUBCOMMANDS},
            "fixloop calls per task": round(sum(len(t.fixloop) for t in traces) / n, 2),
            "tasks with a CASE FAIL before the first edit": sum(t.case_fail_before_edit for t in traces),
            "empty-error outputs per task": round(sum(t.empty_error_outputs for t in traces) / n, 2),
            "outputs cut at 5,000 chars per task": round(sum(t.cut_outputs for t in traces) / n, 2),
            "NEXT lines shown per task": round(len(nexts) / n, 2),
            "NEXT obeyed share": round(sum(checkable) / len(checkable), 2) if checkable else 0.0,
            "mean seconds after the first passing verify": round(sum(after) / len(after), 1) if after else 0.0,
            "mean agent seconds": round(sum(ends) / len(ends), 1) if ends else 0.0,
            "tasks repaired after a failing verify": sum(t.repaired_after_failure for t in traces),
        }
        for key in ("read a gold file before the first edit", "first edit in a gold file"):
            out[f"tasks: {key}"] = sum(s[key] for s in steps)
        return out

    @staticmethod
    def _side(runs: Path | list[Path]) -> tuple[str, dict[str, list[dict]], list[RunAnalysis]]:
        """Name, task -> its rows (one per run that has it: repeats are kept, not overwritten), analyses."""
        analyses = [RunAnalysis(r) for r in (runs if isinstance(runs, list) else [runs])]
        rows: dict[str, list[dict]] = {}
        for a in analyses:
            for r in a.rows():
                rows.setdefault(r["instance_id"], []).append(r)
        return "+".join(a.run.name for a in analyses), rows, analyses

    @staticmethod
    def _merged_behaviour(analyses: list[RunAnalysis], ids: list[str]) -> dict[str, object]:
        parts = [a.behaviour([i for i in ids if i in {r["instance_id"] for r in a.rows()}]) for a in analyses]
        merged: dict[str, object] = {}
        for k in parts[0]:
            vals = [p[k] for p in parts if k in p]
            if k.startswith("mean") or any(w in k for w in ("share", "per task", "rate")):
                weights = [p["tasks"] for p in parts if k in p]
                merged[k] = round(sum(v * w for v, w in zip(vals, weights, strict=True)) / max(1, sum(weights)), 1)
            else:
                merged[k] = sum(vals)
        return merged

    @staticmethod
    def compare(run_a: Path | list[Path], run_b: Path | list[Path]) -> Comparison:
        name_a, a, an_a = RunAnalysis._side(run_a)
        name_b, b, an_b = RunAnalysis._side(run_b)
        common = [t for t in a if t in b]
        solves = lambda side: {t: (sum(map(_is_resolved, side[t])), len(side[t])) for t in common}  # noqa: E731
        sa, sb = solves(a), solves(b)
        rate_a, rate_b = ({t: k / n for t, (k, n) in s.items()} for s in (sa, sb))
        return Comparison(
            name_a, name_b, common,
            round(sum(rate_a.values()), 2), round(sum(rate_b.values()), 2),
            wins=[t for t in common if rate_b[t] > rate_a[t]],
            losses=[t for t in common if rate_a[t] > rate_b[t]],
            both=[t for t in common if rate_a[t] == rate_b[t] > 0],
            mean_a={k: _mean([r for t in common for r in a[t]], k) for k in COMPARE_METRICS},
            mean_b={k: _mean([r for t in common for r in b[t]], k) for k in COMPARE_METRICS},
            behaviour_a=RunAnalysis._merged_behaviour(an_a, common),
            behaviour_b=RunAnalysis._merged_behaviour(an_b, common),
            solves_a=sa, solves_b=sb,
        )

    @staticmethod
    def ladder(runs: list[Path]) -> str:
        """One column per run (rung): solves, time, calls, every behaviour measure, and solved-by-minute T when
        `grade_patches.py --at-minutes` has written regraded_at_<T>/ next to the run."""
        cols, data = [], []
        for run in runs:
            run = Path(run)
            a = RunAnalysis(run)
            rows = a.rows()
            ids = [r["instance_id"] for r in rows]
            name = run.parent.name if run.name == C.REGRADED_DIR_NAME else run.name
            cols.append(name)
            d = {"resolved": f"{sum(_is_resolved(r) for r in rows)}/{len(rows)}",
                 "mean seconds per task": round(_mean(rows, "duration_seconds"), 1),
                 "mean tool calls": round(_mean(rows, "tool_calls"), 1)}
            base = run.parent if run.name == C.REGRADED_DIR_NAME else a.layout.run
            for at in sorted(base.glob(C.REGRADED_AT_GLOB), key=lambda p: float(p.name.split("_")[-1])):
                at_rows = RunAnalysis(at).rows()
                d[f"solved by minute {at.name.split('_')[-1]}"] = f"{sum(_is_resolved(r) for r in at_rows)}/{len(at_rows)}"
            d.update(a.behaviour(ids))
            data.append(d)
        keys = [k for k in dict.fromkeys(k for d in data for k in d)
                if any(str(d.get(k, 0)) not in ("0", "0.0") for d in data)]       # rows that are 0 everywhere say nothing
        lines = ["| measure | " + " | ".join(cols) + " |", "|---|" + "---|" * len(cols)]
        lines += ["| " + k + " | " + " | ".join(str(d.get(k, "-")) for d in data) + " |" for k in keys]
        return "\n".join(lines)

    @staticmethod
    def compaction_report(runs: list[Path]) -> str:
        """Pool several runs: who compacts, when, solve rates with / without compaction, and per-call error rates
        before vs after the first compaction within the same tasks."""
        per_task, pooled = [], []
        for run in runs:
            run = Path(run)
            a = RunAnalysis(run)
            name = run.parent.name if run.name == C.REGRADED_DIR_NAME else run.name
            for r in a.rows():
                tp = a.trace_path(r["instance_id"])
                if not tp.exists():
                    continue
                tr = TraceSummary.from_file(tp)
                pooled.append((_is_resolved(r), tr))
                per_task.append([name, r["instance_id"], r["resolved"], tr.n_calls, tr.compactions,
                                 tr.first_compaction_call or "-", tr.first_successful_edit_call or "-",
                                 ("yes" if tr.edited_before_compaction else "no") if tr.compactions else "-",
                                 tr.lost_rereads])
        frac = lambda xs: f"{sum(xs)}/{len(xs)}"  # noqa: E731
        comp = [(ok, t) for ok, t in pooled if t.compactions]
        plain = [(ok, t) for ok, t in pooled if not t.compactions]
        early = [ok for ok, t in comp if t.edited_before_compaction]
        late = [ok for ok, t in comp if not t.edited_before_compaction]
        phase = [Counter(), Counter()]
        for _, t in comp:
            for side, d in zip(phase, t.compaction_phases, strict=True):
                side.update(d)
        rate = lambda d, k, of="calls": f"{d[k] / d[of]:.2f}" if d[of] else "-"  # noqa: E731
        mean = lambda xs: round(sum(xs) / len(xs), 1) if xs else "-"  # noqa: E731
        summary = {
            "tasks that compacted": frac([bool(t.compactions) for _, t in pooled]),
            "solved, compacted": frac([ok for ok, _ in comp]),
            "solved, not compacted": frac([ok for ok, _ in plain]),
            "solved, compacted, edit before it": frac(early),
            "solved, compacted, no edit before it": frac(late),
            "mean calls, compacted / not": f"{mean([t.n_calls for _, t in comp])} / {mean([t.n_calls for _, t in plain])}",
            "mean first compaction call": mean([t.first_compaction_call for _, t in comp if t.first_compaction_call]),
            "mean compactions per compacted task": mean([t.compactions for _, t in comp]),
            "share of calls after the first compaction": rate(
                {"a": phase[1]["calls"], "calls": phase[0]["calls"] + phase[1]["calls"]}, "a"),
            "lost re-reads per compacted task": mean([t.lost_rereads for _, t in comp]),
        }
        for label, key, of in (("failed calls per call", "failed calls", "calls"),
                               ("content errors per call", "content errors", "calls"),
                               ("edit_file failure rate", "edit_file failed", "edit_file calls"),
                               ("repeats after an error per call", "repeat after error", "calls")):
            summary[f"{label} (before / after compaction)"] = f"{rate(phase[0], key, of)} / {rate(phase[1], key, of)}"
        lines = ["| measure | value |", "|---|---|"] + [f"| {k} | {v} |" for k, v in summary.items()]
        cols = ["run", "task", "resolved", "calls", "compactions", "first compaction call", "first edit call",
                "edit before compaction", "lost re-reads"]
        lines += ["", "| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
        lines += ["| " + " | ".join(str(x) for x in row) + " |" for row in per_task]
        return "\n".join(lines)

    def write_report(self) -> str:
        """Write analysis/summary.md and the per-task timelines; return the summary markdown."""
        out = self.run / "analysis"
        out.mkdir(exist_ok=True)
        tasks = {t["instance_id"]: t for t in map(json.loads, self.tasks_file.read_text().splitlines()) if t}
        summary = self.rows()
        rows, notes = [], []
        for r in summary:
            tid = r["instance_id"]
            task = tasks[tid]
            tp = self.trace_path(tid)
            tr = TraceSummary.from_file(tp) if tp.exists() else None
            pf = self.patches_dir / f"{tid}.patch"
            patch = pf.read_text() if pf.exists() else ""
            agent_files, gold_files, test_files = diff_files(patch), diff_files(task["patch"]), diff_files(task["test_patch"])
            missed = sorted(set(gold_files) - set(agent_files))
            extra = sorted(set(agent_files) - set(gold_files))
            rows.append({
                "task": tid,
                "resolved": r["resolved"],
                "exit": r["test_exit_code"],
                "calls": r["tool_calls"],
                "min": f"{float(r['duration_seconds']) / 60:.1f}" if r["duration_seconds"] else "",
                "first edit": tr.first_edit_call if tr else "",
                "pytest runs": len(tr.pytest_calls) if tr else "",
                "submitted": tr.submitted if tr else "",
                "files ok": "yes" if not missed and not extra else f"missed {len(missed)}, extra {len(extra)}",
                "ran tests/": tr.ran_existing_tests if tr else "",
                "LEAK": f"{len(tr.leaks)}!" if tr and tr.leaks else "",
                "error": r["error"],
            })
            notes.append(
                f"### {tid}\n"
                f"- agent changed: {agent_files or 'nothing'}\n"
                f"- reference changed: {gold_files}\n"
                f"- missed files: {missed or '-'} | extra files: {extra or '-'}\n"
                f"- hidden test files: {test_files}\n"
                f"- tools used: {', '.join(tr.tools) if tr else '-'}\n"
                + (f"- **LEAKAGE AUDIT**: {'; '.join(tr.leaks)}\n" if tr and tr.leaks else "")
                + f"- final message: {short(tr.final_message, 500) if tr else '-'}\n"
            )
            if tr:
                (out / f"{tid}.timeline.md").write_text(f"# {tid} timeline\n\n" + "\n".join(tr.timeline) + "\n")

        cols = list(rows[0].keys())
        table = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
        table += ["| " + " | ".join(str(row[c]) for c in cols) + " |" for row in rows]
        resolved = sum(_is_resolved(r) for r in summary)
        md = (f"# Run analysis: {self.run.name}\n\nResolved {resolved}/{len(summary)}.\n\n"
              "Pytest exit codes: 0 = pass, 1 = tests failed, 2 = interrupted / collection error (tests could not even run), "
              "4 = usage error, 5 = no tests collected.\n\n"
              + "\n".join(table) + "\n\n## Per task\n\n" + "\n".join(notes))
        (out / "summary.md").write_text(md)
        return md


def main() -> int:
    if len(sys.argv) >= 3 and sys.argv[1] == "--ladder":         # one column per run: the v8 ladder report
        print(RunAnalysis.ladder([Path(p) for p in sys.argv[2:]]))
        return 0
    if len(sys.argv) >= 3 and sys.argv[1] == "--compaction":     # pooled compaction impact over several runs
        print(RunAnalysis.compaction_report([Path(p) for p in sys.argv[2:]]))
        return 0
    if len(sys.argv) == 4 and sys.argv[1] == "--compare":   # each side: one run folder or several, comma-separated
        side = lambda arg: [Path(p) for p in arg.split(",")]  # noqa: E731
        print(RunAnalysis.compare(side(sys.argv[2]), side(sys.argv[3])).render())
        return 0
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    print(RunAnalysis(Path(sys.argv[1])).write_report())
    return 0


if __name__ == "__main__":
    sys.exit(main())
