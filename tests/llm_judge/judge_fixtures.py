"""Synthetic fixtures for the judge tests: run folders (local and Kaggle layouts), tasks, and a fake `claude` binary.

No competition data and no real Claude calls. The fake binary records its argv and environment, then answers with a
canned judgement in the same envelope as `claude -p --output-format json`.
"""

from __future__ import annotations

import csv
import json
import os
import stat
import sys
from pathlib import Path

import pytest

SUMMARY_FIELDS = ["instance_id", "repo", "resolved", "test_exit_code", "tool_calls", "duration_seconds",
                  "patch_chars", "error"]

REF_PATCH = "diff --git a/pkg/a.py b/pkg/a.py\n--- a/pkg/a.py\n+++ b/pkg/a.py\n@@ -1 +1 @@\n-x = 1\n+x = 2\n"
TEST_PATCH = "diff --git a/tests/test_a.py b/tests/test_a.py\n--- a/tests/test_a.py\n+++ b/tests/test_a.py\n@@ -0,0 +1 @@\n+def test_x(): ...\n"
SCRATCH_PATCH = "diff --git a/scratch.py b/scratch.py\n--- /dev/null\n+++ b/scratch.py\n@@ -0,0 +1 @@\n+print(1)\n"


def step(elapsed: float, name: str | None = None, args: dict | None = None, msg: str = "", obs: dict | None = None,
         event: str | None = None) -> dict:
    s: dict = {"source": "agent", "message": msg, "extra": {"elapsed_s": elapsed}}
    if name:
        s["tool_calls"] = [{"function_name": name, "arguments": args or {}}]
        s["observation"] = {"content": json.dumps(obs or {"status": "ok"})}
    if event:
        s["extra"]["event_type"] = event
    return s


TESTED_STEPS = [
    step(5, "run_command", {"command": "git grep -n x pkg"}, msg="Find x."),
    step(9, "edit_file", {"filepath": "pkg/a.py", "old_string": "x = 1", "new_string": "x = 2"}),
    step(20, "run_command", {"command": "python -m pytest tests/test_a.py -q > /tmp/o 2>&1; echo PYTEST_EXIT=$?"},
         obs={"status": "ok", "stdout": "PYTEST_EXIT=1\n1 failed"}),
    step(30, "submit_patch", {}),
    step(31, msg="Done.", event="final"),
]
UNTESTED_STEPS = [
    step(5, "read_file", {"filepath": "pkg/a.py"}),
    step(9, "edit_file", {"filepath": "pkg/a.py", "old_string": "x = 1", "new_string": "x = 3"}),
    step(12, "submit_patch", {}),
]


def write_run(root: Path, kind: str, tasks: dict[str, dict]) -> Path:
    """tasks: id -> {resolved, steps, patch, error, tool_calls, test_output, regraded (kaggle only)}."""
    run = root / f"run_{kind}"
    base = run / "debug_out" if kind == "kaggle" else run
    (base / "patches").mkdir(parents=True)
    (run / "results" / "traces").mkdir(parents=True)
    rows = []
    for tid, t in tasks.items():
        patch = t.get("patch", REF_PATCH)
        (base / "patches" / f"{tid}.patch").write_text(patch)
        (run / "results" / "traces" / f"trace_{tid}.json").write_text(json.dumps(
            {"steps": [{"source": "system", "message": "prompt"}, *t.get("steps", TESTED_STEPS)],
             "final_metrics": {"total_tokens": 100}}))
        rows.append({"instance_id": tid, "repo": "org/pkg", "resolved": str(t.get("resolved", False)),
                     "test_exit_code": "0" if t.get("resolved") else "1", "tool_calls": str(t.get("tool_calls", 4)),
                     "duration_seconds": "120.0", "patch_chars": str(len(patch)), "error": t.get("error", "")})
        if kind == "local":
            (base / "task_results").mkdir(exist_ok=True)
            (base / "task_results" / f"{tid}.json").write_text(json.dumps({"test_output": t.get("test_output", "")}))
    with open(base / "summary.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=SUMMARY_FIELDS)
        w.writeheader()
        w.writerows(rows)
    if kind == "kaggle":
        reg = run / "regraded"
        (reg / "test_outputs").mkdir(parents=True)
        with open(reg / "summary.csv", "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=SUMMARY_FIELDS)
            w.writeheader()
            for r in rows:
                t = tasks[r["instance_id"]]
                w.writerow({**r, "resolved": str(t.get("regraded", t.get("resolved", False)))})
                (reg / "test_outputs" / f"{r['instance_id']}.txt").write_text(t.get("regraded_output", "REGRADED OUT"))
    return run


def write_tasks(path: Path, ids: list[str]) -> Path:
    path.write_text("".join(json.dumps({"instance_id": i, "repo": "org/pkg", "problem_statement": f"Fix x in {i}.",
                                        "patch": REF_PATCH, "test_patch": TEST_PATCH}) + "\n" for i in ids))
    return path


@pytest.fixture
def tasks_file(tmp_path: Path) -> Path:
    return write_tasks(tmp_path / "tasks.jsonl", ["pkg_1", "pkg_2", "pkg_3"])


JUDGEMENT = {"primary": "fix_wrong_detail", "secondary": ["verify_ignored_failure"], "first_wrong_step": 2,
             "evidence": [{"step": 2, "quote": "x = 2"}], "confidence": "high", "fixable_by": "prompt",
             "summary": "Set the wrong value."}


class FakeClaude:
    """A `claude` stand-in: answers with `self.response`, logs each call (argv, model, env keys) to calls.jsonl."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.bin = folder / "claude"
        self.log = folder / "calls.jsonl"
        self.response_file = folder / "response.json"
        self.set_response(JUDGEMENT)
        self.bin.write_text(f"""#!{sys.executable}
import json, os, sys
folder = {str(folder)!r}
stdin = sys.stdin.read()
with open(os.path.join(folder, "calls.jsonl"), "a") as f:
    f.write(json.dumps({{"argv": sys.argv[1:], "env": sorted(os.environ), "cwd": os.getcwd(), "stdin": stdin[:200]}}) + "\\n")
resp = json.load(open(os.path.join(folder, "response.json")))
print(json.dumps({{"type": "result", "subtype": "success", "is_error": False, "result": "",
                  "structured_output": resp, "total_cost_usd": 0.01}}))
""")
        self.bin.chmod(self.bin.stat().st_mode | stat.S_IEXEC)

    def set_response(self, response: dict) -> None:
        self.response_file.write_text(json.dumps(response))

    def calls(self) -> list[dict]:
        return [json.loads(line) for line in self.log.read_text().splitlines()] if self.log.exists() else []


@pytest.fixture
def fake_claude(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> FakeClaude:
    folder = tmp_path / "fakebin"
    folder.mkdir()
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setenv("CLAUDE_BIN", str(folder / "claude"))
    return FakeClaude(folder)


@pytest.fixture(autouse=True)
def _no_real_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    if "ANTHROPIC_API_KEY" in os.environ:
        monkeypatch.delenv("ANTHROPIC_API_KEY")
