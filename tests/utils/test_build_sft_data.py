"""Spec for build_sft_data.SftBuilder: solved 31B traces -> chat examples in the v10 setting (synthetic data only)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from utils.build_sft_data import SftBuilder

SYSTEM = "You fix bugs.\n## The task statement, verbatim\n{problem_description}\n{hints?}\n"
TOOLS = ["run_command", "read_file", "edit_file", "write_file", "submit_patch", "get_code_neighbors",
         "search_similar_code", "get_code_subgraph"]


def first_message(minutes: str = "15.0", hints: str = "", code_tools: bool = False) -> str:
    return ("You are evaluating a software engineering task for repository o/r.\n\nProblem Statement:\nFix f.\n"
            + (f"\n## Hints:\n{hints}\n" if hints else "")
            + f"\n## Task Budget (Session terminates when any budget is exhausted)\n- Time allowance: {minutes} minutes\n"
            "- Tool calls allowance: 40 calls\n- Max loop iterations: 80 turns\n\n## Instructions:\n0. x\n"
            + ("## Code Intelligence Tools\nlong text\n\n" if code_tools else "")
            + "## Workspace Layout\ntree\n")


def call(t: float, name: str, args: dict, out: str = '{"status": "ok"}', thought: str = "thinking", prompt: int = 5000):
    return {"source": "agent", "message": thought, "tool_calls": [{"tool_call_id": f"c{t}", "function_name": name,
            "arguments": args}], "observation": {"content": out}, "metrics": {"prompt_tokens": prompt,
            "completion_tokens": 10}, "extra": {"event_type": "thinking", "elapsed_s": t}}


def trace(steps: list, user: str | None = None) -> dict:
    return {"steps": [{"source": "system", "message": "old system prompt", "extra": {"event_type": "system_instruction"}},
                      {"source": "user", "message": user or first_message(), "extra": {"event_type": "task_prompt"}},
                      *steps]}


SUBMIT_OK = '{"status": "ok", "patch_size": 120, "files_changed": 1}'
SOLVED = [call(1, "run_command", {"command": "git grep -n f"}), call(2, "edit_file", {"filepath": "a.py"}),
          call(3, "submit_patch", {}, SUBMIT_OK),
          {"source": "agent", "message": "Done", "extra": {"event_type": "final", "elapsed_s": 4}}]


@pytest.fixture
def world(tmp_path: Path):
    bundle = tmp_path / "bundle"
    (bundle / "prompts").mkdir(parents=True)
    (bundle / "prompts" / "system.md").write_text(SYSTEM)
    (bundle / "agent.yaml").write_text("name: a\ninstruction: !include prompts/system.md\ntools:\n"
                                       + "".join(f"  - {t}\n" for t in TOOLS))
    (bundle / "eval_config.yaml").write_text("evaluation:\n  max_time_minutes: 6\n  max_tool_calls: 40\n  max_turns: 80\n")
    tasks = tmp_path / "tasks.jsonl"
    rows = [{"instance_id": t, "problem_statement": "Fix f.", "hints_text": h, "patch": "+++ b/a.py\n",
             "test_patch": "+++ b/tests/test_a.py\n+def test_secret_name():\n"} for t, h in
            (("t1", ""), ("t2", "Public hint."), ("t3", ""), ("t4", ""))]
    tasks.write_text("".join(json.dumps(r) + "\n" for r in rows))
    return tmp_path, bundle, tasks


def make_run(root: Path, name: str, traces: dict[str, dict], solved: set[str]) -> Path:
    run = root / name
    (run / "results" / "traces").mkdir(parents=True, exist_ok=True)
    (run / "regraded").mkdir(exist_ok=True)
    for tid, t in traces.items():
        (run / "results" / "traces" / f"trace_{tid}.json").write_text(json.dumps(t))
    (run / "regraded" / "summary.csv").write_text(
        "instance_id,resolved\n" + "".join(f"{t},{t in solved}\n" for t in traces))
    return run


def build(world, runs, teacher=(), heldout=()):
    _, bundle, tasks = world
    return SftBuilder(bundle, tasks, heldout=set(heldout)).build(runs, teacher_runs=set(teacher))


def test_example_is_rebuilt_in_the_target_setting(world) -> None:
    root, _, _ = world
    run = make_run(root, "r1", {"t1": trace(SOLVED)}, {"t1"})
    [ex] = build(world, [run])
    msgs = ex["messages"]
    assert msgs[0] == {"role": "system", "content": SYSTEM.replace("{problem_description}", "Fix f.").replace("{hints?}", "")}
    user = msgs[1]["content"]
    assert "- Time allowance: 6.0 minutes" in user and "15.0" not in user
    assert "## Code Intelligence Tools" in user and user.index("## Code Intelligence") < user.index("## Workspace Layout")
    assert msgs[2]["role"] == "assistant" and msgs[2]["reasoning_content"] == "thinking"
    assert msgs[2]["tool_calls"][0]["function"] == {"name": "run_command", "arguments": {"command": "git grep -n f"}}
    assert msgs[3] == {"role": "tool", "tool_call_id": "c1", "name": "run_command", "content": '{"status": "ok"}'}
    assert msgs[-1] == {"role": "assistant", "content": "Done"}
    assert ex["task"] == "t1" and ex["n_calls"] == 3 and not ex["teacher"]


def test_only_solved_tasks_and_never_held_out_or_ood(world) -> None:
    root, _, _ = world
    run = make_run(root, "r1", {"t1": trace(SOLVED), "t3": trace(SOLVED)}, {"t1"})
    ood = make_run(root, "v2_31b_ood45", {"t4": trace(SOLVED)}, {"t4"})
    assert [e["task"] for e in build(world, [run, ood])] == ["t1"]
    assert build(world, [run], heldout={"t1"}) == []


def test_trajectory_with_a_tool_outside_the_target_is_dropped(world) -> None:
    root, _, _ = world
    steps = [call(1, "run_skill_script", {"args": ["x"]}), *SOLVED]
    assert build(world, [make_run(root, "r1", {"t1": trace(steps)}, {"t1"})]) == []


def test_cut_at_first_compaction_and_after_submit(world) -> None:
    root, _, _ = world
    steps = [call(1, "run_command", {"command": "a"}, prompt=15000), call(2, "run_command", {"command": "b"}, prompt=6000),
             call(3, "submit_patch", {}, SUBMIT_OK)]
    [ex] = build(world, [make_run(root, "r1", {"t1": trace(steps)}, {"t1"})])
    assert ex["n_calls"] == 1 and ex["cut"] == "compaction"
    steps = [*SOLVED[:3], call(5, "run_command", {"command": "git status"}), call(6, "submit_patch", {}, SUBMIT_OK)]
    [ex] = build(world, [make_run(root, "r2", {"t1": trace(steps)}, {"t1"})])
    assert ex["n_calls"] == 3 and ex["cut"] == "submit"


def test_per_task_cap_keeps_the_shortest(world) -> None:
    root, bundle, tasks = world
    runs = []
    for k in range(5):
        extra = [call(0.5 + i / 10, "read_file", {"filepath": "a.py"}) for i in range(k)]
        runs.append(make_run(root, f"r{k}", {"t1": trace(extra + SOLVED)}, {"t1"}))
    assert [e["n_calls"] for e in build(world, runs)] == [3]                     # default: one per task
    out = SftBuilder(bundle, tasks, max_per_task=3).build(runs)
    assert [e["n_calls"] for e in out] == [3, 4, 5]


def test_teacher_hint_is_removed_and_public_hint_kept(world) -> None:
    root, _, _ = world
    user = first_message(hints="Public hint.\n\nThe fix changes these files: a.py.\nAfter the fix, these tests must pass: "
                               "tests/test_a.py::test_secret_name.")
    [ex] = build(world, [make_run(root, "v10t", {"t2": trace(SOLVED, user=user)}, {"t2"})], teacher={"v10t"})
    assert "## Hints:\nPublic hint.\n" in ex["messages"][1]["content"] and "test_secret_name" not in json.dumps(ex)
    assert ex["messages"][0]["content"].endswith("Fix f.\nPublic hint.\n") and ex["teacher"]


def test_teacher_trajectory_citing_the_hint_is_dropped(world) -> None:
    root, _, _ = world
    for thought in ("The hint says a.py.", "Run test_secret_name first."):
        steps = [call(1, "run_command", {"command": "x"}, thought=thought), *SOLVED[1:]]
        run = make_run(root, "v10t", {"t1": trace(steps)}, {"t1"})
        assert build(world, [run], teacher={"v10t"}) == []
