"""Summarise a debug run downloaded from Kaggle (kaggle kernels output ... -p data/runs/<name>).

For every task it reads the ATIF trace (results/traces/trace_<id>.json), the agent patch
(debug_out/patches/<id>.patch) and the task's reference fix / hidden tests (data/tasks.jsonl), and writes:

  <run>/analysis/summary.md        one table row per task + per-task notes
  <run>/analysis/<id>.timeline.md  every agent step: thinking excerpt, tool call, output excerpt, elapsed time

Usage:
    python src/utils/analyze_run.py data/runs/v1_debug
"""

from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
TASKS = REPO_ROOT / "data" / "tasks.jsonl"
EDIT_TOOLS = {"edit_file", "write_file"}


def diff_files(diff: str) -> list[str]:
    return re.findall(r"^\+\+\+ b/(\S+)", diff or "", re.M)


def short(text: object, n: int = 300) -> str:
    s = text if isinstance(text, str) else json.dumps(text, ensure_ascii=False)
    s = s.replace("\r", "")
    return s if len(s) <= n else s[:n] + f" … [{len(s)} chars]"


def parse_observation(obs: object) -> str:
    """Tool outputs are JSON strings inside {'content': ...}; pull out the useful part."""
    content = obs.get("content") if isinstance(obs, dict) else obs
    try:
        data = json.loads(content) if isinstance(content, str) else content
    except (json.JSONDecodeError, TypeError):
        return short(content, 400)
    if isinstance(data, dict):
        parts = []
        for key in ("status", "exit_code", "error", "stdout", "stderr", "content", "patch_size", "files_changed"):
            if key in data and data[key] not in ("", None):
                parts.append(f"{key}={short(data[key], 400)}")
        return " | ".join(parts) or short(data, 400)
    return short(data, 400)


def analyse_trace(path: Path) -> dict:
    t = json.loads(path.read_text())
    steps = t.get("steps", [])
    calls, timeline = [], []
    for s in steps:
        if s.get("source") != "agent":
            continue
        elapsed = (s.get("extra") or {}).get("elapsed_s")
        msg = s.get("message") or ""
        tcs = s.get("tool_calls") or []
        obs = s.get("observation")
        if not tcs:
            timeline.append(f"- **t={elapsed:.0f}s** (text) {short(msg, 400)}" if elapsed else f"- (text) {short(msg, 400)}")
            continue
        for tc in tcs:
            calls.append({"name": tc.get("function_name"), "args": tc.get("arguments") or {}, "t": elapsed})
            timeline.append(
                f"- **#{len(calls)} t={elapsed:.0f}s `{tc.get('function_name')}`** {short(tc.get('arguments'), 350)}\n"
                f"  - thought: {short(msg, 250)}\n"
                f"  - output: {parse_observation(obs)}"
            )
    first_edit = next((i + 1 for i, c in enumerate(calls) if c["name"] in EDIT_TOOLS), None)
    if first_edit is None:  # edits via shell (sed -i, cat >, python -c) also count
        first_edit = next((i + 1 for i, c in enumerate(calls)
                           if c["name"] == "run_command" and re.search(r"sed -i|>\s*/workspace|apply", str(c["args"]))), None)
    ran_tests = [i + 1 for i, c in enumerate(calls) if c["name"] == "run_command" and "pytest" in str(c["args"])]
    submitted = any(c["name"] == "submit_patch" for c in calls)
    final = next((s.get("message") for s in reversed(steps) if (s.get("extra") or {}).get("event_type") == "final"), "")
    return {
        "n_calls": len(calls),
        "tools": [c["name"] for c in calls],
        "first_edit_call": first_edit,
        "pytest_calls": ran_tests,
        "submitted": submitted,
        "final_message": final,
        "tokens": (t.get("final_metrics") or {}).get("total_tokens"),
        "timeline": timeline,
    }


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    run = Path(sys.argv[1]).resolve()
    out = run / "analysis"
    out.mkdir(exist_ok=True)
    tasks = {json.loads(l)["instance_id"]: json.loads(l) for l in open(TASKS)}
    summary = list(csv.DictReader(open(run / "debug_out" / "summary.csv")))

    rows, notes = [], []
    for r in summary:
        tid = r["instance_id"]
        task = tasks[tid]
        trace_path = run / "results" / "traces" / f"trace_{tid}.json"
        tr = analyse_trace(trace_path) if trace_path.exists() else None
        patch = (run / "debug_out" / "patches" / f"{tid}.patch").read_text() if (run / "debug_out" / "patches" / f"{tid}.patch").exists() else ""
        agent_files, gold_files, test_files = diff_files(patch), diff_files(task["patch"]), diff_files(task["test_patch"])
        missed = sorted(set(gold_files) - set(agent_files))
        extra = sorted(set(agent_files) - set(gold_files))
        rows.append({
            "task": tid,
            "resolved": r["resolved"],
            "exit": r["test_exit_code"],
            "calls": r["tool_calls"],
            "min": f"{float(r['duration_seconds']) / 60:.1f}" if r["duration_seconds"] else "",
            "first edit": tr["first_edit_call"] if tr else "",
            "pytest runs": len(tr["pytest_calls"]) if tr else "",
            "submitted": tr["submitted"] if tr else "",
            "files ok": "yes" if not missed and not extra else f"missed {len(missed)}, extra {len(extra)}",
            "error": r["error"],
        })
        notes.append(
            f"### {tid}\n"
            f"- agent changed: {agent_files or 'nothing'}\n"
            f"- reference changed: {gold_files}\n"
            f"- missed files: {missed or '-'} | extra files: {extra or '-'}\n"
            f"- hidden test files: {test_files}\n"
            f"- tools used: {', '.join(tr['tools']) if tr else '-'}\n"
            f"- final message: {short(tr['final_message'], 500) if tr else '-'}\n"
        )
        if tr:
            (out / f"{tid}.timeline.md").write_text(f"# {tid} timeline\n\n" + "\n".join(tr["timeline"]) + "\n")

    cols = list(rows[0].keys())
    table = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    table += ["| " + " | ".join(str(row[c]) for c in cols) + " |" for row in rows]
    resolved = sum(r["resolved"] == "True" for r in summary)
    md = (f"# Run analysis: {run.name}\n\nResolved {resolved}/{len(summary)}.\n\n"
          "Pytest exit codes: 0 = pass, 1 = tests failed, 2 = interrupted / collection error (tests could not even run), "
          "4 = usage error, 5 = no tests collected.\n\n"
          + "\n".join(table) + "\n\n## Per task\n\n" + "\n".join(notes))
    (out / "summary.md").write_text(md)
    print(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
