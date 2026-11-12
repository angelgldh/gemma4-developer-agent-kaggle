"""Summarise an agent run: a Kaggle debug run (data/runs/<name>, layout debug_out/...) or a local run
(data/local_eval/runs/<name>, layout summary.csv + patches/ + task_results/), and compare two runs.

For every task it reads the ATIF trace (results/traces/trace_<id>.json), the agent patch
(debug_out/patches/<id>.patch) and the task's reference fix / hidden tests (data/tasks.jsonl), and writes:

  <run>/analysis/summary.md        one table row per task + per-task notes
  <run>/analysis/<id>.timeline.md  every agent step: thinking excerpt, tool call, output excerpt, elapsed time

Also reports behaviour metrics (ran existing tests, first edit, cap hits) and a leakage audit: any tool call that
touches the answers or the host (tasks.jsonl, /kaggle/input, *.patch outside /workspace, /Users/...) is flagged,
and that task should not count.

Usage:
    python src/utils/analyze_run.py data/runs/v1_debug
    python src/utils/analyze_run.py data/local_eval/runs/exp_A
    python src/utils/analyze_run.py --compare data/local_eval/runs/exp_A data/local_eval/runs/exp_B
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
LEAK_PATTERNS = [r"tasks\.jsonl", r"/kaggle/input", r"test_patch", r"gold", r"/Users/", r"\.\./\.\./", r"snapshots/",
                 r"(?<!/workspace/)[\w/.-]*\.patch\b"]


def leak_hits(calls: list[dict]) -> list[str]:
    hits = []
    for i, c in enumerate(calls, 1):
        text = json.dumps(c["args"])
        for pat in LEAK_PATTERNS:
            if re.search(pat, text):
                hits.append(f"#{i} {c['name']}: {short(text, 160)}")
                break
    return hits


def ran_existing_tests(calls: list[dict]) -> bool:
    return any(c["name"] == "run_command" and re.search(r"pytest\s+\S*tests?/", str(c["args"])) for c in calls)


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
        "leaks": leak_hits(calls),
        "ran_existing_tests": ran_existing_tests(calls),
        "n_calls": len(calls),
        "tools": [c["name"] for c in calls],
        "first_edit_call": first_edit,
        "pytest_calls": ran_tests,
        "submitted": submitted,
        "final_message": final,
        "tokens": (t.get("final_metrics") or {}).get("total_tokens"),
        "timeline": timeline,
    }


def layout(run: Path) -> tuple[Path, Path]:
    """(summary.csv, patches dir) for a Kaggle debug run or a local run."""
    if (run / "debug_out" / "summary.csv").exists():
        return run / "debug_out" / "summary.csv", run / "debug_out" / "patches"
    return run / "summary.csv", run / "patches"


def compare(run_a: Path, run_b: Path) -> int:
    a = {r["instance_id"]: r for r in csv.DictReader(open(layout(run_a)[0]))}
    b = {r["instance_id"]: r for r in csv.DictReader(open(layout(run_b)[0]))}
    common = [t for t in a if t in b]
    ok = lambda r: str(r.get("resolved")) == "True"
    wins = [t for t in common if ok(b[t]) and not ok(a[t])]
    losses = [t for t in common if ok(a[t]) and not ok(b[t])]
    both = [t for t in common if ok(a[t]) and ok(b[t])]
    print(f"# Compare A={run_a.name}  B={run_b.name}  ({len(common)} common tasks)\n")
    print(f"A resolved {sum(ok(a[t]) for t in common)} | B resolved {sum(ok(b[t]) for t in common)} | both {len(both)}")
    print(f"B wins ({len(wins)}): {', '.join(wins) or '-'}")
    print(f"B losses ({len(losses)}): {', '.join(losses) or '-'}")
    mean = lambda rows, k: sum(float(r[k]) for r in rows if r.get(k) not in ("", None)) / max(1, sum(r.get(k) not in ("", None) for r in rows))
    for k in ("tool_calls", "duration_seconds"):
        print(f"mean {k}: A {mean([a[t] for t in common], k):.1f} | B {mean([b[t] for t in common], k):.1f}")
    print("\nNote: with temperature 1.0 two runs of the same config differ by a few tasks; treat small gaps as noise.")
    return 0


def main() -> int:
    if len(sys.argv) == 4 and sys.argv[1] == "--compare":
        return compare(Path(sys.argv[2]).resolve(), Path(sys.argv[3]).resolve())
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    run = Path(sys.argv[1]).resolve()
    out = run / "analysis"
    out.mkdir(exist_ok=True)
    tasks = {json.loads(l)["instance_id"]: json.loads(l) for l in open(TASKS)}
    summary_csv, patches_dir = layout(run)
    summary = list(csv.DictReader(open(summary_csv)))

    rows, notes = [], []
    for r in summary:
        tid = r["instance_id"]
        task = tasks[tid]
        trace_path = run / "results" / "traces" / f"trace_{tid}.json"
        tr = analyse_trace(trace_path) if trace_path.exists() else None
        patch = (patches_dir / f"{tid}.patch").read_text() if (patches_dir / f"{tid}.patch").exists() else ""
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
            "ran tests/": tr["ran_existing_tests"] if tr else "",
            "LEAK": f"{len(tr['leaks'])}!" if tr and tr["leaks"] else "",
            "error": r["error"],
        })
        notes.append(
            f"### {tid}\n"
            f"- agent changed: {agent_files or 'nothing'}\n"
            f"- reference changed: {gold_files}\n"
            f"- missed files: {missed or '-'} | extra files: {extra or '-'}\n"
            f"- hidden test files: {test_files}\n"
            f"- tools used: {', '.join(tr['tools']) if tr else '-'}\n"
            + (f"- **LEAKAGE AUDIT**: {'; '.join(tr['leaks'])}\n" if tr and tr["leaks"] else "")
            + f"- final message: {short(tr['final_message'], 500) if tr else '-'}\n"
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
