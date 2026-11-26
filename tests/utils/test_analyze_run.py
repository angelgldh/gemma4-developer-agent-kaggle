"""Spec for run analysis (src/utils/analyze_run.py). Synthetic traces only (same shape as the harness's ATIF traces)."""

from __future__ import annotations

import csv
import json
from pathlib import Path

from common.repo_utils import diff_files
from utils.analyze_run import RunAnalysis, TraceSummary, leak_hits, short


def step(elapsed: float, name: str | None = None, args: dict | None = None, msg: str = "", obs: dict | None = None,
         event: str | None = None, metrics: dict | None = None) -> dict:
    s: dict = {"source": "agent", "message": msg, "extra": {"elapsed_s": elapsed}}
    if metrics:
        s["metrics"] = metrics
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
    # binary files (e.g. a core dump) have a `diff --git` header but no `+++` line
    assert diff_files("diff --git a/x.py b/x.py\n--- a/x.py\n+++ b/x.py\ndiff --git a/core b/core\nGIT binary patch\n") \
        == ["x.py", "core"]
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


# ---- behaviour metrics (Phase 3 decision rule) ----------------------------------------------------------------------
BEHAVIOUR_STEPS = [
    step(5, msg="The user wants me to continue."),                                     # text-only turn
    step(9, "run_command", {"command": "git grep -n foo"}),
    step(12, "run_command", {"command": "cat > /tmp/check.py << 'EOF'\nprint(1)\nEOF"}),
    step(14, "run_command", {"command": "python /tmp/check.py"}),
    step(20, "edit_file", {"filepath": "a.py", "old_string": "x", "new_string": "y"}),
    step(30, "run_command", {"command": "python -m pytest tests/t.py -q > /tmp/o 2>&1; echo PYTEST_EXIT=$?"},
         obs={"status": "ok", "stdout": "PYTEST_EXIT=1\n1 failed"}),
    step(40, "run_command", {"command": "python -m pytest tests/t.py -q > /tmp/o 2>&1; echo PYTEST_EXIT=$?"},
         obs={"status": "ok", "stdout": "PYTEST_EXIT=0\n3 passed"}),
    step(41, msg="Fixed.", event="final"),
]


def test_behaviour_metrics(tmp_path: Path) -> None:
    t = TraceSummary.from_file(write_trace(tmp_path / "t.json", BEHAVIOUR_STEPS))
    assert t.text_turns == 1                    # the final message does not count
    assert t.calls_before_first_edit == 3
    assert t.tmp_checks == 1                    # running a /tmp script, not writing it
    assert t.pytest_exits_seen == [1, 0]
    assert t.saw_failing_tests is True


def test_text_turns_count_model_replies_not_events(tmp_path: Path) -> None:
    # The harness logs one model reply as several events (thinking, text, tool call) sharing elapsed_s.
    steps = [
        step(22.1, msg="Thinking about it.", event="thinking"),
        step(22.1, msg="I'll grep first.", event="text"),
        step(22.1, "run_command", {"command": "git grep -n foo"}),     # same reply: not a text-only turn
        step(30.0, msg="Still planning.", event="thinking"),
        step(30.0, msg="Let me plan more.", event="text"),              # a reply without a tool call: 1 turn
        step(41.0, "submit_patch", {}),
        step(42.0, msg="Done.", event="final"),
    ]
    assert TraceSummary.from_file(write_trace(tmp_path / "t.json", steps)).text_turns == 1


def test_compare_accepts_several_runs_per_side_and_reports_behaviour(tmp_path: Path) -> None:
    a1 = _run(tmp_path / "A1", [{"instance_id": "t1", "resolved": "True", "tool_calls": 10, "duration_seconds": 60}])
    a2 = _run(tmp_path / "A2", [{"instance_id": "t2", "resolved": "False", "tool_calls": 28, "duration_seconds": 720}])
    b = _run(tmp_path / "B", [{"instance_id": "t1", "resolved": "True", "tool_calls": 9, "duration_seconds": 50},
                              {"instance_id": "t2", "resolved": "True", "tool_calls": 12, "duration_seconds": 100}])
    cmp = RunAnalysis.compare([a1, a2], [b])
    assert cmp.common == ["t1", "t2"] and cmp.wins == ["t2"]
    assert "hit call cap" in cmp.render() and "behaviour" in cmp.render().lower()
    assert "k/N" not in cmp.render()                    # no task ran twice: no per-task solve table


def test_compare_counts_repeats_of_the_same_task(tmp_path: Path) -> None:
    """Repeats (probe sessions, REPEATS=2): a task in two runs of one side counts as k/N, it is not overwritten."""
    row = lambda t, ok: {"instance_id": t, "resolved": str(ok), "tool_calls": 10, "duration_seconds": 60}  # noqa: E731
    a1 = _run(tmp_path / "A_r1", [row("t1", True), row("t2", False), row("t3", True)])
    a2 = _run(tmp_path / "A_r2", [row("t1", False), row("t2", False), row("t3", True)])
    b1 = _run(tmp_path / "B_r1", [row("t1", True), row("t2", True), row("t3", True)])
    b2 = _run(tmp_path / "B_r2", [row("t1", True), row("t2", False), row("t3", False)])
    cmp = RunAnalysis.compare([a1, a2], [b1, b2])
    assert cmp.solves_a == {"t1": (1, 2), "t2": (0, 2), "t3": (2, 2)}
    assert cmp.solves_b == {"t1": (2, 2), "t2": (1, 2), "t3": (1, 2)}
    assert cmp.resolved_a == 1.5 and cmp.resolved_b == 2.0          # mean solves per repeat
    assert cmp.wins == ["t1", "t2"] and cmp.losses == ["t3"] and cmp.both == []
    text = cmp.render()
    assert "k/N" in text and "| t1 | 1/2 | 2/2 |" in text


# ---- skill and graph usage (v4a staged routine) ---------------------------------------------------------------------
SKILL_STEPS = [
    step(3, "load_skill", {"skill_name": "step2-locate-code-with-grep-and-graph-tools"}),
    step(6, "run_skill_script", {"skill_name": "step2-locate-code-with-grep-and-graph-tools",
                                 "file_path": "scripts/outline_file.py", "args": ["pkg/a.py"]}),
    step(9, "search_similar_code", {"query": "parse"}),
    step(12, "load_skill", {"skill_name": "step3-make-minimal-safe-edit"}),
    step(12, "load_skill", {"skill_name": "step3-make-minimal-safe-edit"}),          # loaded twice: counted once
    step(40, "edit_file", {"filepath": "a.py", "old_string": "x", "new_string": "y"}),
    step(50, "submit_patch", {}),
]


def test_skill_and_graph_usage(tmp_path: Path) -> None:
    t = TraceSummary.from_file(write_trace(tmp_path / "t.json", SKILL_STEPS))
    assert t.skills_loaded == ["step2-locate-code-with-grep-and-graph-tools", "step3-make-minimal-safe-edit"]
    assert t.skill_script_calls == 1 and t.graph_calls == 1
    assert t.first_edit_call == 6 and t.first_edit_seconds == 40


def test_behaviour_reports_skill_usage(tmp_path: Path) -> None:
    run = _run(tmp_path / "r", [{"instance_id": "a", "resolved": "False", "tool_calls": "7", "duration_seconds": "60"},
                                {"instance_id": "b", "resolved": "False", "tool_calls": "4", "duration_seconds": "60"}])
    write_trace(run / "results" / "traces" / "trace_a.json", SKILL_STEPS)
    write_trace(run / "results" / "traces" / "trace_b.json", STEPS)
    b = RunAnalysis(run).behaviour(["a", "b"])
    assert b["tasks that loaded a skill"] == 1 and b["mean skills loaded"] == 1.0
    assert b["tasks that ran a skill script"] == 1 and b["tasks using graph tools"] == 1
    assert b["mean seconds to first edit"] == 27.5          # (40 + 15) / 2


# ---- tests-first routine markers (v5/v6 skill scripts) ------------------------------------------------------------
def script_step(t: float, script_path: str, args: list, stdout: str) -> dict:
    return step(t, "run_skill_script", {"skill_name": "s", "file_path": script_path, "args": args},
                obs={"stdout": stdout, "stderr": ""})


REPRO_OK_STEPS = [
    script_step(5, "scripts/repro_gate.py", ["before"], "REPRO_GATE phase=before status=FAILS_AS_EXPECTED attempt=1\nok"),
    script_step(9, "scripts/p2p_baseline.py", ["save", "a.py"], "P2P_BASELINE saved=7 files=tests/test_a.py"),
    step(20, "edit_file", {"filepath": "a.py", "old_string": "x", "new_string": "y"}),
    script_step(25, "scripts/repro_gate.py", ["after"], "REPRO_GATE phase=after status=STILL_FAILS attempt=1 reproduced=yes"),
    script_step(26, "scripts/p2p_baseline.py", ["check"], "P2P_CHECK new_failures=2\n  tests/test_a.py::t"),
    step(30, "edit_file", {"filepath": "a.py", "old_string": "y", "new_string": "z"}),
    script_step(35, "scripts/repro_gate.py", ["after"], "REPRO_GATE phase=after status=FIXED attempt=1 reproduced=yes"),
    script_step(36, "scripts/p2p_baseline.py", ["check"], "P2P_CHECK new_failures=0"),
    script_step(37, "scripts/candidates.py", ["try", "a", "b"],
                "CANDIDATE name=minimal applied=yes repro=FIXED p2p_new=0\nCANDIDATE name=broad applied=no repro=- p2p_new=-"),
    script_step(38, "scripts/candidates.py", ["pick"], "PICKED name=minimal reason=repro FIXED"),
    step(40, "submit_patch", {}),
]
NO_REPRO_STEPS = [
    script_step(5, "scripts/repro_gate.py", ["before"], "REPRO_GATE phase=before status=PASSES_ALREADY attempt=1"),
    script_step(8, "scripts/repro_gate.py", ["before"],
                "REPRO_GATE phase=before status=TEST_ERROR attempt=2 decision=NO_REPRO\nNO_REPRO: stop"),
    step(12, "submit_patch", {}),
]


def test_tests_first_markers(tmp_path: Path) -> None:
    t = TraceSummary.from_file(write_trace(tmp_path / "t.json", REPRO_OK_STEPS))
    assert t.repro_gates == [("before", "FAILS_AS_EXPECTED"), ("after", "STILL_FAILS"), ("after", "FIXED")]
    assert t.reproduced and t.repro_fixed and not t.no_repro
    assert t.p2p_baseline_saved and t.p2p_new_failures == [2, 0]
    assert t.candidates == [("minimal", "yes", "FIXED"), ("broad", "no", "-")] and t.picked == "minimal"
    n = TraceSummary.from_file(write_trace(tmp_path / "n.json", NO_REPRO_STEPS))
    assert n.no_repro and not n.reproduced and not n.repro_fixed and n.picked is None


def test_behaviour_reports_tests_first_metrics(tmp_path: Path) -> None:
    run = _run(tmp_path / "r", [{"instance_id": "a", "resolved": "True", "tool_calls": "9", "duration_seconds": "60"},
                                {"instance_id": "b", "resolved": "True", "tool_calls": "2", "duration_seconds": "20"},
                                {"instance_id": "c", "resolved": "False", "tool_calls": "4", "duration_seconds": "60"}])
    write_trace(run / "results" / "traces" / "trace_a.json", REPRO_OK_STEPS)
    write_trace(run / "results" / "traces" / "trace_b.json", NO_REPRO_STEPS)
    write_trace(run / "results" / "traces" / "trace_c.json", STEPS)
    b = RunAnalysis(run).behaviour(["a", "b", "c"])
    assert b["tasks that reproduced the issue"] == 1 and b["tasks NO_REPRO"] == 1
    assert b["resolved among NO_REPRO"] == 1 and b["tasks with repro FIXED"] == 1
    assert b["tasks where P2P caught a regression"] == 1 and b["tasks that tried candidates"] == 1


# ---- v7: the issue's examples run first (issue_probe.py markers) ----------------------------------------------------
PROBE_STEPS = [
    script_step(4, "scripts/issue_probe.py", {"issue": "..."},
                "ISSUE_PROBE examples=2 ran=2 bug_shown=1 frames=1\nEXPERIMENTS ..."),
    step(10, "read_file", {"filepath": "a.py"}),
    step(20, "edit_file", {"filepath": "a.py", "old_string": "x", "new_string": "y"}),
    script_step(25, "scripts/issue_probe.py", {"after": "yes"},
                "ISSUE_PROBE_AFTER changed=1 now_expected=1 experiments=2\n[experiment 1] CHANGED"),
    step(30, "submit_patch", {}),
]
PROBE_LATE_STEPS = [step(3, "read_file", {"filepath": "a.py"}),
                    script_step(6, "scripts/issue_probe.py", {"issue": "..."},
                                "ISSUE_PROBE examples=0 ran=0 bug_shown=0 frames=0\nNo runnable Python example"),
                    step(9, "submit_patch", {})]


def test_issue_probe_markers_and_use_check(tmp_path: Path) -> None:
    t = TraceSummary.from_file(write_trace(tmp_path / "t.json", PROBE_STEPS))
    assert t.issue_probe == {"examples": 2, "ran": 2, "bug_shown": 1, "frames": 1}
    assert t.probe_first and t.probe_after == {"changed": 1, "now_expected": 1, "experiments": 2}
    late = TraceSummary.from_file(write_trace(tmp_path / "l.json", PROBE_LATE_STEPS))
    assert late.issue_probe["examples"] == 0 and not late.probe_first and late.probe_after is None


def test_behaviour_reports_issue_probe_metrics(tmp_path: Path) -> None:
    run = _run(tmp_path / "r", [{"instance_id": "a", "resolved": "True", "tool_calls": "5", "duration_seconds": "30"},
                                {"instance_id": "b", "resolved": "False", "tool_calls": "3", "duration_seconds": "9"},
                                {"instance_id": "c", "resolved": "False", "tool_calls": "4", "duration_seconds": "60"}])
    write_trace(run / "results" / "traces" / "trace_a.json", PROBE_STEPS)
    write_trace(run / "results" / "traces" / "trace_b.json", PROBE_LATE_STEPS)
    write_trace(run / "results" / "traces" / "trace_c.json", STEPS)
    b = RunAnalysis(run).behaviour(["a", "b", "c"])
    assert b["tasks that ran issue_probe"] == 2 and b["tasks with issue_probe as first call"] == 1
    assert b["tasks with a runnable issue example"] == 1 and b["tasks where an example showed the bug"] == 1
    assert b["tasks that re-ran the examples after an edit"] == 1 and b["tasks where an example now matches"] == 1


# ---- tool-call behaviour (the v8 ladder's measures) -----------------------------------------------------------------
def err(msg: str, kind: str = "") -> dict:
    return {"status": "error", "error_type": kind, "error_message": msg}


MISSING = "Invoking `edit_file()` failed as the following mandatory input parameters are not present: old_string"
HEREDOC_EDIT = ("python - <<'EOF'\nfrom pathlib import Path\np = Path('pkg/a.py'); s = p.read_text()\n"
                "assert s.count('x') == 1\np.write_text(s.replace('x', 'y'))\nEOF")
TOOL_STEPS = [
    step(5, "run_command", {"command": "git grep -n foo"}),
    step(8, "read_file", {"filepath": "pkg/a.py", "start_line": 1, "end_line": 40}),
    step(10, "read_file", {"filepath": "pkg/a.py", "start_line": 1, "end_line": 40}),                     # re-read
    step(12, "write_file", {"filepath": "/tmp/r.py", "content": "print(1)"},
         obs=err("Path traversal detected: '/tmp/r.py' escapes workspace root.", "FileWriteError")),      # harness
    step(14, "run_command", {"command": "python /tmp/r.py"}),
    step(15, "run_command", {"command": "python /tmp/r.py"}),                                              # re-run, no edit
    step(20, "edit_file", {"filepath": "pkg/a.py", "new_string": "y\n`,old_string:"}, obs=err(MISSING)),  # format slip
    step(21, "edit_file", {"filepath": "pkg/a.py", "new_string": "y\n`,old_string:"}, obs=err(MISSING)),  # same again
    step(25, "edit_file", {"filepath": "pkg/a.py", "old_string": "zz", "new_string": "y"},
         obs=err("Failed to replace: old_string not found.", "FileEditError")),                           # content
    step(30, "run_command", {"command": HEREDOC_EDIT}),                                                    # heredoc edit
    step(40, "run_command", {"command": "python /tmp/r.py"}),                                              # re-run after edit
    step(45, "submit_patch", {}, obs={"status": "ok", "patch_size": 10, "files_changed": 1}),
    step(46, "submit_patch", {}, obs={"status": "ok", "patch_size": 10, "files_changed": 1}),             # repeat submit
    step(52, "submit_patch", {}, obs={"status": "ok", "patch_size": 10, "files_changed": 1}),
    step(53, msg="Done", event="final"),
]


def test_tool_behaviour_measures(tmp_path: Path) -> None:
    t = TraceSummary.from_file(write_trace(tmp_path / "t.json", TOOL_STEPS))
    assert t.error_categories == {"harness": 1, "format": 2, "content": 1}
    assert t.malformed_calls == {"edit_file": 2}
    assert t.repeat_after_error == 1                      # the second identical malformed edit
    assert t.reruns_without_edit == 1 and t.rereads == 1
    assert t.edits == {"edit_file_ok": 0, "edit_file_failed": 3, "heredoc": 1}
    assert t.first_successful_edit_call == 10 and t.first_successful_edit_seconds == 30
    assert t.submits == 3 and t.seconds_after_first_submit == 8
    assert t.wasted_calls == 8                             # 4 failed calls + 1 re-read + 1 re-run + 2 repeat submits
    assert t.tool_counts["write_file"] == 1


def test_behaviour_rows_and_ladder_report(tmp_path: Path) -> None:
    a = _run(tmp_path / "v8", [{"instance_id": "t1", "resolved": "True", "tool_calls": "14", "duration_seconds": "53"}])
    write_trace(a / "results" / "traces" / "trace_t1.json", TOOL_STEPS)
    b = _run(tmp_path / "v8r1", [{"instance_id": "t1", "resolved": "False", "tool_calls": "6", "duration_seconds": "31"}])
    write_trace(b / "results" / "traces" / "trace_t1.json", STEPS)
    beh = RunAnalysis(a).behaviour(["t1"])
    assert beh["malformed calls per task"] == 2.0 and beh["wasted call share"] == 0.57
    assert beh["repeat submits per task"] == 2.0 and beh["tasks first edit after call 12"] == 0
    report = RunAnalysis.ladder([a, b])
    assert "| measure | v8 | v8r1 |" in report and "| resolved | 1/1 | 0/1 |" in report
    assert "| malformed calls per task | 2.0 | 0.0 |" in report


def test_regraded_folder_finds_the_runs_traces(tmp_path: Path) -> None:
    run = _run(tmp_path / "v8", [{"instance_id": "t1", "resolved": "False", "tool_calls": "14", "duration_seconds": "53"}])
    write_trace(run / "results" / "traces" / "trace_t1.json", TOOL_STEPS)
    _run(run / "regraded", [{"instance_id": "t1", "resolved": "True", "tool_calls": "14", "duration_seconds": "53"}])
    _run(run / "regraded_at_8", [{"instance_id": "t1", "resolved": "False", "tool_calls": "14", "duration_seconds": "53"}])
    report = RunAnalysis.ladder([run / "regraded"])
    assert "| resolved | 1/1 |" in report and "| solved by minute 8 | 0/1 |" in report
    assert "| malformed calls per task | 2.0 |" in report                      # behaviour from the run's traces


# ---- session 2 measures: verify, repro, before/after, output size, long turns, new files in the patch ------------
VERIFY = ("python -c \"import ast,sys; [ast.parse(open(f).read()) for f in sys.argv[1:]]\" pkg/a.py && "
          "timeout 150 python -m pytest tests/test_a.py -q > /tmp/out.txt 2>&1; echo PYTEST_EXIT=$?; tail -n 5 /tmp/out.txt")
BEFORE_AFTER = ("git stash -q && timeout 20 python /tmp/repro.py > /tmp/before.txt 2>&1; git stash pop -q && "
                "timeout 20 python /tmp/repro.py > /tmp/after.txt 2>&1; diff /tmp/before.txt /tmp/after.txt | head -30")
S2_STEPS = [
    step(5, "run_command", {"command": "cat > /tmp/repro.py << 'EOF'\nprint(1)\nEOF"},
         metrics={"prompt_tokens": 5000, "completion_tokens": 100}),
    step(8, "run_command", {"command": "timeout 20 python /tmp/repro.py"}, obs={"status": "ok", "stdout": "x" * 200},
         metrics={"prompt_tokens": 6000, "completion_tokens": 50}),
    step(20, "run_command", {"command": HEREDOC_EDIT}, metrics={"prompt_tokens": 7000, "completion_tokens": 1600}),
    step(30, "run_command", {"command": VERIFY}, obs={"status": "ok", "exit_code": 0, "stdout": "PYTEST_EXIT=4\n"},
         metrics={"prompt_tokens": 9000, "completion_tokens": 80}),
    step(35, "run_command", {"command": BEFORE_AFTER}, metrics={"prompt_tokens": 9500, "completion_tokens": 60}),
    step(40, "submit_patch", {}, obs={"status": "ok", "patch_size": 10, "files_changed": 1},
         metrics={"prompt_tokens": 9900, "completion_tokens": 20}),
    step(41, msg="Done", event="final"),
]


def test_session2_trace_measures(tmp_path: Path) -> None:
    t = TraceSummary.from_file(write_trace(tmp_path / "t.json", S2_STEPS))
    assert t.first_edit_call == 3                          # a heredoc edit is an edit
    assert t.tmp_runs_before_first_edit == 1               # writing the script is not running it
    assert t.tested_after_last_edit and t.syntax_checks == 1
    assert t.pytest_could_not_run == 1                     # exit 4: the test could not run
    assert t.before_after_diffs == 1
    assert t.long_turns == 1 and t.max_prompt_tokens == 9900
    assert t.mean_output_chars > 0


def test_tested_after_last_edit_needs_a_check_after_the_edit(tmp_path: Path) -> None:
    t = TraceSummary.from_file(write_trace(tmp_path / "t.json", [
        step(5, "run_command", {"command": VERIFY}), step(9, "run_command", {"command": HEREDOC_EDIT}),
        step(10, "submit_patch", {})]))
    assert not t.tested_after_last_edit and t.tmp_runs_before_first_edit == 0


def test_behaviour_reports_session2_rows_and_new_files(tmp_path: Path) -> None:
    run = _run(tmp_path / "v8r5", [{"instance_id": "t1", "resolved": "True", "tool_calls": "6", "duration_seconds": "41"}])
    write_trace(run / "results" / "traces" / "trace_t1.json", S2_STEPS)
    (run / "patches").mkdir()
    (run / "patches" / "t1.patch").write_text(
        "diff --git a/pkg/a.py b/pkg/a.py\n--- a/pkg/a.py\n+++ b/pkg/a.py\n@@ -1 +1 @@\n-x\n+y\n"
        "diff --git a/repro.py b/repro.py\nnew file mode 100644\n--- /dev/null\n+++ b/repro.py\n@@ -0,0 +1 @@\n+print(1)\n")
    beh = RunAnalysis(run).behaviour(["t1"])
    assert beh["tasks tested after the last edit"] == 1 and beh["tasks with a syntax check"] == 1
    assert beh["tasks with a /tmp run before the first edit"] == 1 and beh["tasks with a before/after diff"] == 1
    assert beh["pytest could-not-run exits per task"] == 1.0
    assert beh["long turns per task"] == 1.0 and beh["mean max prompt tokens"] == 9900
    assert beh["new files in patches"] == 1
    report = RunAnalysis.ladder([run / "regraded"]) if (run / "regraded").exists() else RunAnalysis.ladder([run])
    assert "| new files in patches | 1 |" in report


# ---- compaction (ADK drops tool results once the prompt reaches the token threshold) -------------------------------
def _p(tokens: int) -> dict:
    return {"prompt_tokens": tokens, "completion_tokens": 50}


NOT_FOUND = {"status": "error", "error": "old_string not found in pkg/a.py"}
COMPACT_STEPS = [
    step(5, "read_file", {"filepath": "pkg/a.py"}, metrics=_p(5000)),
    step(9, "run_command", {"command": "sed -n 1,80p pkg/b.py"}, metrics=_p(9000)),
    step(12, "edit_file", {"filepath": "pkg/a.py", "old_string": "x", "new_string": "y"}, metrics=_p(14500)),
    step(15, "read_file", {"filepath": "pkg/a.py", "start_line": 10}, metrics=_p(4000)),     # compacted here
    step(18, "edit_file", {"filepath": "pkg/b.py", "old_string": "q", "new_string": "r"}, obs=NOT_FOUND,
         metrics=_p(4800)),
    step(20, "run_command", {"command": "cat pkg/b.py"}, metrics=_p(5200)),
    step(22, "read_file", {"filepath": "pkg/c.py"}, metrics=_p(6000)),                       # new file: not lost
    step(25, "submit_patch", {}, metrics=_p(6500)),
    step(26, msg="Done", event="final", metrics=_p(6600)),
]


def test_compaction_is_a_prompt_drop_after_the_threshold(tmp_path: Path) -> None:
    t = TraceSummary.from_file(write_trace(tmp_path / "t.json", COMPACT_STEPS))
    assert t.compactions == 1 and t.first_compaction_call == 4
    assert t.edited_before_compaction
    assert t.lost_rereads == 2                       # a.py (read_file) and b.py (sed, then cat) read again
    before, after = t.compaction_phases
    assert (before["calls"], after["calls"]) == (3, 5)
    assert (before["content errors"], after["content errors"]) == (0, 1)
    assert (before["edit_file failed"], after["edit_file failed"]) == (0, 1)


def test_no_compaction_below_the_threshold(tmp_path: Path) -> None:
    steps = [step(5, "read_file", {"filepath": "a.py"}, metrics=_p(9000)),
             step(6, "read_file", {"filepath": "a.py"}, metrics=_p(8000)),    # a drop, but never reached 14336
             step(7, "submit_patch", {}, metrics=_p(8500))]
    t = TraceSummary.from_file(write_trace(tmp_path / "t.json", steps))
    assert t.compactions == 0 and t.first_compaction_call is None and t.lost_rereads == 0
    assert t.compaction_phases[1]["calls"] == 0


def test_compaction_report_pools_runs(tmp_path: Path) -> None:
    a = _run(tmp_path / "A", [{"instance_id": "t1", "resolved": "True", "tool_calls": "8", "duration_seconds": "26"},
                              {"instance_id": "t2", "resolved": "False", "tool_calls": "3", "duration_seconds": "7"}])
    write_trace(a / "results" / "traces" / "trace_t1.json", COMPACT_STEPS)
    write_trace(a / "results" / "traces" / "trace_t2.json", [
        step(5, "read_file", {"filepath": "a.py"}, metrics=_p(5000)), step(7, "submit_patch", {}, metrics=_p(5500))])
    report = RunAnalysis.compaction_report([a])
    assert "| tasks that compacted | 1/2 |" in report
    assert "| solved, compacted | 1/1 |" in report and "| solved, not compacted | 0/1 |" in report
    assert "| A | t1 | True | 8 | 1 | 4 | 3 | yes | 2 |" in report


def test_compaction_on_the_final_reply_has_no_call_after_it(tmp_path: Path) -> None:
    steps = [step(5, "read_file", {"filepath": "a.py"}, metrics=_p(15000)),
             step(9, msg="Done", event="final", metrics=_p(5000))]
    run = _run(tmp_path / "A", [{"instance_id": "t1", "resolved": "False", "tool_calls": "1", "duration_seconds": "9"}])
    write_trace(run / "results" / "traces" / "trace_t1.json", steps)
    t = TraceSummary.from_file(run / "results" / "traces" / "trace_t1.json")
    assert t.compactions == 1 and t.first_compaction_call is None
    assert "| mean first compaction call | - |" in RunAnalysis.compaction_report([run])
    assert RunAnalysis(run).behaviour(["t1"])["mean first compaction call"] == 0


# ---- session 3: fixloop script, s3r1c commands, NEXT lines, step level ---------------------------------------------
def fl(t: float, args: list, stdout: str) -> dict:
    return step(t, "run_skill_script", {"skill_name": "fix-loop", "file_path": "scripts/fixloop.py", "args": args},
                obs={"stdout": stdout, "stderr": ""})


S3_EDIT = ("python - <<'EOF'\nfrom pathlib import Path\np = Path(\"pkg/a.py\"); s = p.read_text()\n"
           "p.write_text(s.replace('x', 'y'))\nEOF")
S3_STEPS = [
    fl(5, ["start", "parse"], "START 'parse': 1 source hits\nCLOSEST TEST: tests/test_a.py\nNEXT: read pkg/a.py around line 3"),
    step(8, "read_file", {"filepath": "pkg/a.py", "start_line": 1, "end_line": 40}),
    step(10, "run_command", {"command": "cat > /tmp/cases.py << 'EOF'\ncase('e', lambda: f(''), 0)\nEOF"}),
    fl(12, ["repro"], "REPRO on the current code: 0/1 PASS, 1 FAIL\nCASE e: expected 0, got ValueError('') at pkg/a.py:3"
                      " -> FAIL\nNEXT: the bug is shown: make the minimal edit so the FAIL cases pass, then run verify"),
    step(20, "run_command", {"command": S3_EDIT}, obs={"status": "ok", "exit_code": 0, "stdout": "edited"}),
    fl(30, ["verify", "tests/test_a.py"], "VERIFY #1: SYNTAX ok, CASES 1/1 PASS, PYTEST_EXIT=1 (failures) (1 NEW, 0 "
       "PRE-EXISTING)\nCASE e: expected 0 | before ValueError('') -> FAIL | now 0 -> PASS\nNEXT: fix the NEW failure"
       " shown above (narrow the change, never delete a check), then run verify again (repair 1 of 2)"),
    step(35, "run_command", {"command": S3_EDIT}, obs={"status": "ok", "exit_code": 0, "stdout": "edited"}),
    fl(40, ["verify"], "VERIFY #2: SYNTAX ok, CASES 1/1 PASS, PYTEST_EXIT=1 (failures) (0 NEW, 2 PRE-EXISTING)\n"
       "NOTES (/tmp/notes.md):\nVERIFY #1: CASES 1/1, PYTEST_EXIT=1, NEW 1, PRE 0\n"
       "NEXT: run git status --short, remove scratch files you created in /workspace, call submit_patch, reply Done"),
    step(50, "run_command", {"command": "python /tmp/x.py"}, obs={"status": "ok", "stdout": "Failed: \nmore"}),
    step(60, "submit_patch", {}),
    step(61, msg="Done", event="final"),
]


def test_session3_trace_measures(tmp_path: Path) -> None:
    t = TraceSummary.from_file(write_trace(tmp_path / "t.json", S3_STEPS))
    assert t.fixloop_counts == {"start": 1, "repro": 1, "verify": 2}
    assert t.case_fail_before_edit                                 # the repro's FAIL came before the edit
    assert [v for _, _, v in t.case_verdicts] == ["FAIL", "PASS"]   # "now" verdict, not the "before" one
    assert t.empty_error_outputs == 1
    assert [ok for _, _, ok in t.next_lines] == [True, True, True, True]    # submit within NEXT_OBEY_WINDOW calls
    assert t.seconds_after_first_pass == 21.0                     # from verify #2 (only pre-existing) to the end
    assert t.repaired_after_failure
    assert t.pytest_calls == [6, 8]                               # fixloop verify runs pytest
    assert t.pytest_exits_seen == [1, 1]                          # its own VERIFY line only, not the notes echo
    assert t.tested_after_last_edit and t.syntax_checks == 2
    assert t.gold_steps(["pkg/a.py"]) == {"read a gold file before the first edit": True,
                                          "first edit in a gold file": True}
    assert t.gold_steps(["pkg/b.py"])["first edit in a gold file"] is False


def test_session3_s3r1c_case_lines_and_no_fixloop(tmp_path: Path) -> None:
    t = TraceSummary.from_file(write_trace(tmp_path / "t.json", [
        step(5, "run_command", {"command": "cat > /tmp/cases.py << 'EOF'\nx\nEOF\ncd /workspace && timeout 20 python "
                                           "/tmp/cases.py 2>&1 | tail -n 40"},
             obs={"status": "ok", "stdout": "CASE none: expected 1, got ValueError('') at /workspace/a.py:3 -> FAIL"}),
        step(9, "run_command", {"command": S3_EDIT}, obs={"status": "ok", "exit_code": 0}),
        step(10, "submit_patch", {})]))
    assert t.case_fail_before_edit and t.fixloop == [] and t.next_lines == []


def test_behaviour_reports_session3_rows(tmp_path: Path) -> None:
    run = _run(tmp_path / "s3r2", [{"instance_id": "t1", "resolved": "True", "tool_calls": "9", "duration_seconds": "61"}])
    write_trace(run / "results" / "traces" / "trace_t1.json", S3_STEPS)
    tasks = tmp_path / "tasks.jsonl"
    tasks.write_text(json.dumps({"instance_id": "t1", "patch": "--- a/pkg/a.py\n+++ b/pkg/a.py\n@@ -1 +1 @@\n-x\n+y\n"}))
    beh = RunAnalysis(run, tasks_file=tasks).behaviour(["t1"])
    assert beh["tasks that ran fixloop verify"] == 1 and beh["fixloop calls per task"] == 4.0
    assert beh["tasks with a CASE FAIL before the first edit"] == 1
    assert beh["NEXT lines shown per task"] == 4.0 and beh["NEXT obeyed share"] == 1.0
    assert beh["mean seconds after the first passing verify"] == 21.0 and beh["mean agent seconds"] == 61.0
    assert beh["tasks: first edit in a gold file"] == 1 and beh["tasks repaired after a failing verify"] == 1


def test_next_not_obeyed_when_the_asked_action_never_comes(tmp_path: Path) -> None:
    reads = [step(20 + k, "read_file", {"filepath": "pkg/a.py"}) for k in range(3)]
    t = TraceSummary.from_file(write_trace(tmp_path / "t.json", [
        fl(5, ["verify"], "VERIFY #1: SYNTAX ok, CASES 1/1 PASS, PYTEST_EXIT=0 (pass)\nNEXT: run git status --short, "
                          "call submit_patch, reply Done"), *reads, step(30, "submit_patch", {})]))
    assert [ok for _, _, ok in t.next_lines] == [False]
