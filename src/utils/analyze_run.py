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
"""

from __future__ import annotations

import csv
import json
import re
import sys
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path

from common.constants import PUBLIC_TASKS_FILE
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

    @classmethod
    def from_file(cls, path: Path) -> TraceSummary:
        t = json.loads(Path(path).read_text())
        steps = t.get("steps", [])
        calls, timeline = [], []
        # One model reply is logged as several events (thinking, text, tool call) with the same elapsed_s.
        replies: dict[object, bool] = {}   # reply key -> has a tool call (or is the final answer)
        for i, s in enumerate(steps):
            if s.get("source") != "agent":
                continue
            elapsed = (s.get("extra") or {}).get("elapsed_s")
            msg = s.get("message") or ""
            tcs = s.get("tool_calls") or []
            obs = s.get("observation")
            key = elapsed if elapsed is not None else f"step{i}"
            replies[key] = replies.get(key, False) or bool(tcs) or (s.get("extra") or {}).get("event_type") == "final"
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
        return cls(calls, timeline, final, (t.get("final_metrics") or {}).get("total_tokens"), text_turns)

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
        first = next((i + 1 for i, c in enumerate(self.calls) if c["name"] in C.EDIT_TOOLS), None)
        if first is None:  # edits via shell (sed -i, cat >, python -c) also count
            first = next((i + 1 for i, c in enumerate(self.calls)
                          if c["name"] == "run_command" and re.search(C.SHELL_EDIT_PATTERN, str(c["args"]))), None)
        return first

    @property
    def pytest_calls(self) -> list[int]:
        return [i + 1 for i, c in enumerate(self.calls) if c["name"] == "run_command" and "pytest" in str(c["args"])]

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
        return [int(m) for c in self.calls if c["name"] == "run_command" for m in re.findall(C.PYTEST_EXIT_PATTERN, c["obs"])]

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
        return self.layout.trace(task_id)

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
            edits = [t.first_edit_seconds for t in traces if t.first_edit_seconds is not None]
            if edits:
                out["mean seconds to first edit"] = round(sum(edits) / len(edits), 1)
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
            if k.startswith("mean"):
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
