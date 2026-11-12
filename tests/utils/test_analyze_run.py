"""Spec for run analysis (src/utils/analyze_run.py). Synthetic traces only (same shape as the harness's ATIF traces)."""

from __future__ import annotations

import csv
import json
from pathlib import Path

from common.repo_utils import diff_files
from utils.analyze_run import RunAnalysis, TraceSummary, leak_hits, short


def step(elapsed: float, name: str | None = None, args: dict | None = None, msg: str = "", obs: dict | None = None,
         event: str | None = None) -> dict:
    s: dict = {"source": "agent", "message": msg, "extra": {"elapsed_s": elapsed}}
    if name:
        s["tool_calls"] = [{"function_name": name, "arguments": args or {}}]
        s["observation"] = {"content": json.dumps(obs or {"status": "ok"})}
    if event:
        s["extra"]["event_type"] = event
    return s


def write_trace(path: Path, steps: list[dict]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"steps": [{"source": "system", "message": "prompt"}, *steps],
                                "final_metrics": {"total_tokens": 1234}}))
    return path


STEPS = [
    step(5, "run_command", {"command": "git grep -n foo"}),
    step(9, "read_file", {"filepath": "pkg/a.py", "start_line": 1, "end_line": 40}),
    step(15, "edit_file", {"filepath": "pkg/a.py", "old_string": "x", "new_string": "y"}),
    step(30, "run_command", {"command": "python -m pytest tests/test_a.py -q > /tmp/out.txt 2>&1; echo $?"}),
    step(31, "submit_patch", {}),
    step(32, msg="Done: fixed a.", event="final"),
]


def test_trace_summary_basic_metrics(tmp_path: Path) -> None:
    t = TraceSummary.from_file(write_trace(tmp_path / "t.json", STEPS))
    assert t.n_calls == 5
    assert t.tools == ["run_command", "read_file", "edit_file", "run_command", "submit_patch"]
    assert t.first_edit_call == 3
    assert t.pytest_calls == [4]
    assert t.ran_existing_tests and t.submitted
    assert t.final_message == "Done: fixed a."
    assert t.tokens == 1234
    assert t.leaks == []
    assert len(t.timeline) == 6  # 5 calls + 1 text step


def test_shell_edit_counts_as_first_edit(tmp_path: Path) -> None:
    steps = [step(1, "run_command", {"command": "ls"}), step(2, "run_command", {"command": "sed -i s/a/b/ x.py"})]
    assert TraceSummary.from_file(write_trace(tmp_path / "t.json", steps)).first_edit_call == 2


def test_leak_patterns_flag_answers_and_host_paths() -> None:
    calls = [{"name": "run_command", "args": {"command": "cat /kaggle/input/x/tasks.jsonl"}},
             {"name": "read_file", "args": {"filepath": "/Users/me/secret"}},
             {"name": "run_command", "args": {"command": "git apply /tmp/fix.patch"}},
             {"name": "read_file", "args": {"filepath": "src/ok.py"}}]
    hits = leak_hits(calls)
    assert [h.split()[0] for h in hits] == ["#1", "#2", "#3"]


def test_helpers() -> None:
    assert diff_files("--- a/x.py\n+++ b/x.py\n+++ b/y/z.py\n") == ["x.py", "y/z.py"]
    assert short("abcdef", 3) == "abc … [6 chars]"


def _run(root: Path, rows: list[dict]) -> Path:
    root.mkdir(parents=True)
    with open(root / "summary.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["instance_id", "resolved", "tool_calls", "duration_seconds"])
        w.writeheader()
        w.writerows(rows)
    return root


def test_compare_counts_wins_and_losses(tmp_path: Path) -> None:
    a = _run(tmp_path / "A", [{"instance_id": "t1", "resolved": "True", "tool_calls": 10, "duration_seconds": 60},
                              {"instance_id": "t2", "resolved": "False", "tool_calls": 20, "duration_seconds": 120}])
    b = _run(tmp_path / "B", [{"instance_id": "t1", "resolved": "False", "tool_calls": 12, "duration_seconds": 60},
                              {"instance_id": "t2", "resolved": "True", "tool_calls": 8, "duration_seconds": 30}])
    cmp = RunAnalysis.compare(a, b)
    assert cmp.wins == ["t2"] and cmp.losses == ["t1"] and cmp.both == []
    assert cmp.mean_a["tool_calls"] == 15 and cmp.mean_b["tool_calls"] == 10


def test_layout_detects_kaggle_and_local(tmp_path: Path) -> None:
    (tmp_path / "k" / "debug_out").mkdir(parents=True)
    (tmp_path / "k" / "debug_out" / "summary.csv").write_text("instance_id\n")
    (tmp_path / "l").mkdir()
    assert RunAnalysis(tmp_path / "k").summary_csv == tmp_path / "k" / "debug_out" / "summary.csv"
    assert RunAnalysis(tmp_path / "l").patches_dir == tmp_path / "l" / "patches"
