"""Spec for the trace judge (src/llm_judge/judge_traces.py). Synthetic runs and a fake `claude` binary only."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from judge_fixtures import JUDGEMENT, SCRATCH_PATCH, TESTED_STEPS, UNTESTED_STEPS, step, write_run

from llm_judge import judge_traces as J
from llm_judge.codebook import codebook_version
from llm_judge.judge_traces import DossierBuilder, JudgeReport, SeedEval, TraceJudge, child_env, load_tasks


def builder(tmp_path: Path, tasks_file: Path, kind: str = "local", **tasks: dict) -> DossierBuilder:
    run = write_run(tmp_path, kind, tasks or {"pkg_1": {}})
    return DossierBuilder(run, load_tasks([tasks_file]))


# ---- dossier and facts --------------------------------------------------------------------------------------------
def test_local_dossier_has_statement_facts_timeline_and_test_output(tmp_path, tasks_file):
    d = builder(tmp_path, tasks_file, pkg_1={"test_output": "E   AssertionError: 2 != 3"}).build("pkg_1")
    for part in ("Fix x in pkg_1.", "## Facts", "Step 1", "Step 3", "git grep -n x pkg", "+x = 2", "test_a.py",
                 "AssertionError: 2 != 3"):
        assert part in d.text, part
    assert d.facts["pytest_calls"] == 1 and d.facts["saw_failing_tests"] is True and d.facts["submitted"] is True
    assert d.facts["resolved"] is False and d.facts["missed_files"] == [] and d.facts["extra_files"] == []
    assert d.facts["skills_loaded"] == [] and d.facts["graph_calls"] == 0 and d.facts["first_edit_seconds"] == 9
    assert d.facts["fixloop_calls"] == {} and d.facts["next_lines"] == [] and d.facts["case_fail_before_edit"] is False


def test_kaggle_dossier_prefers_the_local_regrade(tmp_path, tasks_file):
    d = builder(tmp_path, tasks_file, "kaggle",
                pkg_1={"resolved": False, "regraded": True, "regraded_output": "3 passed (regraded)"}).build("pkg_1")
    assert d.facts["resolved"] is True and d.facts["grade_source"] == "regraded"
    assert "3 passed (regraded)" in d.text


def test_huge_patch_is_truncated_and_stray_files_are_facts(tmp_path, tasks_file):
    core = "diff --git a/core b/core\nGIT binary patch\n" + "z" * 200_000
    d = builder(tmp_path, tasks_file, pkg_1={"patch": SCRATCH_PATCH + core}).build("pkg_1")
    assert "[truncated" in d.text and len(d.text) < 120_000
    assert set(d.facts["extra_files"]) == {"scratch.py", "core"} and d.facts["missed_files"] == ["pkg/a.py"]


def test_timeout_cap_and_text_only_facts(tmp_path, tasks_file):
    steps = [step(3, msg="thinking", event="thinking"), step(3, msg="plan only", event="text"), *UNTESTED_STEPS]
    d = builder(tmp_path, tasks_file, pkg_1={"steps": steps, "tool_calls": 28,
                                             "error": "Agent exceeded session timeout (7.0 min)"}).build("pkg_1")
    assert d.facts["timeout"] and d.facts["hit_call_cap"] and d.facts["text_turns"] == 1
    assert d.facts["pytest_calls"] == 0 and "reply without a tool call" in d.text


def test_thinking_in_the_final_reply_is_not_a_text_only_step(tmp_path, tasks_file):
    steps = [*UNTESTED_STEPS, step(15, msg="I submitted it.", event="thinking"), step(15, msg="Done.", event="final")]
    d = builder(tmp_path, tasks_file, pkg_1={"steps": steps}).build("pkg_1")
    assert "reply without a tool call" not in d.text and "**Final answer**" in d.text


def test_checks_before_the_first_edit_do_not_count_as_verification(tmp_path, tasks_file):
    steps = [step(2, "run_command", {"command": "python /tmp/repro.py"}), *UNTESTED_STEPS]
    d = builder(tmp_path, tasks_file, pkg_1={"steps": steps}).build("pkg_1")
    assert d.facts["tmp_checks"] == 1 and d.facts["checks_after_first_edit"] == 0
    d2 = builder(tmp_path / "b", tasks_file, pkg_1={"steps": TESTED_STEPS}).build("pkg_1")
    assert d2.facts["checks_after_first_edit"] == 1


def test_input_hash_changes_with_content(tmp_path, tasks_file):
    b = builder(tmp_path, tasks_file, pkg_1={}, pkg_2={"steps": UNTESTED_STEPS})
    assert b.build("pkg_1").input_hash != b.build("pkg_2").input_hash
    assert b.task_ids() == ["pkg_1", "pkg_2"]


# ---- the Claude call ------------------------------------------------------------------------------------------------
def test_refuses_to_run_with_an_api_key(monkeypatch, fake_claude):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    with pytest.raises(RuntimeError, match="ANTHROPIC_API_KEY"):
        TraceJudge()


def test_child_env_drops_the_api_key():
    env = child_env({"PATH": "/bin", "ANTHROPIC_API_KEY": "sk-x", "HOME": "/h"})
    assert "ANTHROPIC_API_KEY" not in env and env["PATH"] == "/bin"


def test_judge_run_writes_results_with_a_safe_command(tmp_path, tasks_file, fake_claude):
    b = builder(tmp_path, tasks_file, pkg_1={}, pkg_2={})
    results = TraceJudge(jobs=2).judge_run(b)
    assert [r["task_id"] for r in results] == ["pkg_1", "pkg_2"] and all(r["error"] is None for r in results)
    saved = json.loads((b.run / "analysis" / "judge" / "pkg_1.json").read_text())
    assert saved["judgement"] == JUDGEMENT and saved["codebook_version"] == codebook_version()
    assert saved["conflicts"] == [] and saved["facts"]["pytest_calls"] == 1
    call = fake_claude.calls()[0]
    assert "-p" in call["argv"] and "--json-schema" in call["argv"] and "--bare" not in call["argv"]
    assert call["argv"][call["argv"].index("--model") + 1] == "sonnet"
    assert "ANTHROPIC_API_KEY" not in call["env"]
    assert not Path(call["cwd"]).resolve().is_relative_to(Path(__file__).resolve().parents[2])  # outside the repo
    assert "Fix x in pkg_" in call["stdin"] or "# Task" in call["stdin"]


def test_cache_skips_unchanged_and_force_or_new_codebook_rejudges(tmp_path, tasks_file, fake_claude, monkeypatch):
    b = builder(tmp_path, tasks_file, pkg_1={})
    TraceJudge().judge_run(b)
    TraceJudge().judge_run(b)
    assert len(fake_claude.calls()) == 1
    TraceJudge(force=True).judge_run(b)
    assert len(fake_claude.calls()) == 2
    monkeypatch.setattr(J, "codebook_version", lambda: "new-version")
    TraceJudge().judge_run(b)
    assert len(fake_claude.calls()) == 3


def test_invalid_output_is_recorded_not_raised(tmp_path, tasks_file, fake_claude):
    fake_claude.set_response({"primary": "not_a_label", "secondary": []})
    (r,) = TraceJudge().judge_run(builder(tmp_path, tasks_file, pkg_1={}))
    assert r["error"] and r["judgement"] is None


def test_label_contradicting_facts_is_a_conflict(tmp_path, tasks_file, fake_claude):
    fake_claude.set_response({**JUDGEMENT, "primary": "verify_never_tested", "secondary": []})
    (r,) = TraceJudge().judge_run(builder(tmp_path, tasks_file, pkg_1={"steps": TESTED_STEPS}))
    assert r["error"] is None and r["conflicts"] and "verify_never_tested" in r["conflicts"][0]


def test_escalate_rejudges_low_confidence_with_the_bigger_model(tmp_path, tasks_file, fake_claude):
    fake_claude.set_response({**JUDGEMENT, "confidence": "low"})
    (r,) = TraceJudge(escalate="opus").judge_run(builder(tmp_path, tasks_file, pkg_1={}))
    models = [c["argv"][c["argv"].index("--model") + 1] for c in fake_claude.calls()]
    assert models == ["sonnet", "opus"] and r["model"] == "opus" and r["escalated_from"]["model"] == "sonnet"


def test_dry_run_writes_dossiers_without_calling(tmp_path, tasks_file, fake_claude):
    b = builder(tmp_path, tasks_file, pkg_1={})
    TraceJudge(dry_run=True).judge_run(b)
    assert fake_claude.calls() == [] and (b.run / "analysis" / "judge" / "pkg_1.dossier.md").exists()


# ---- report, compare, seed agreement ----------------------------------------------------------------------------
def judged(tmp_path, tasks_file, fake_claude, name: str, primaries: dict[str, str]) -> Path:
    tasks = {tid: {"resolved": p.startswith("resolved")} for tid, p in primaries.items()}
    run = write_run(tmp_path / name, "local", tasks)
    b = DossierBuilder(run, load_tasks([tasks_file]))
    for tid, primary in primaries.items():
        fake_claude.set_response({**JUDGEMENT, "primary": primary, "secondary": []})
        TraceJudge().judge_run(b, [tid])
    return run


def test_report_counts_failure_modes(tmp_path, tasks_file, fake_claude):
    run = judged(tmp_path, tasks_file, fake_claude, "a",
                 {"pkg_1": "fix_wrong_detail", "pkg_2": "fix_wrong_detail", "pkg_3": "resolved_clean"})
    md = JudgeReport(run).write()
    assert (run / "analysis" / "failure_modes.md").read_text() == md
    assert "| fix_wrong_detail | 2 |" in md and "| fix | 2 |" in md and "| prompt | 2 |" in md
    assert "Judged 3/3" in md
    assert md.count("| fix | 2 |") == 1                     # each phase listed once (phases have several labels)


def test_compare_shows_failure_mode_deltas(tmp_path, tasks_file, fake_claude):
    a = judged(tmp_path, tasks_file, fake_claude, "a", {"pkg_1": "fix_wrong_detail", "pkg_2": "budget_timeout"})
    b = judged(tmp_path, tasks_file, fake_claude, "b", {"pkg_1": "fix_wrong_detail", "pkg_2": "fix_incomplete"})
    md = JudgeReport.compare([a], [b])
    assert "| budget_timeout | 1 | 0 | -1 |" in md and "| fix_incomplete | 0 | 1 | +1 |" in md
    assert "2 common tasks" in md


def test_seed_agreement(tmp_path, tasks_file, fake_claude):
    run = judged(tmp_path, tasks_file, fake_claude, "a", {"pkg_1": "fix_wrong_detail", "pkg_2": "budget_timeout"})
    seed = tmp_path / "seed.jsonl"
    seed.write_text("".join(json.dumps(r) + "\n" for r in [
        {"run": str(run), "task_id": "pkg_1", "primary": "fix_wrong_detail", "secondary": ["verify_ignored_failure"],
         "fixable_by": "prompt", "reviewed": False},
        {"run": str(run), "task_id": "pkg_2", "primary": "explore_over_exploration", "secondary": [],
         "fixable_by": "budget", "reviewed": False},
    ]))
    res = SeedEval(seed).evaluate()
    assert res["n"] == 2 and res["primary_agreement"] == 0.5 and res["fixable_agreement"] == 0.5
    assert res["disagreements"][0]["task_id"] == "pkg_2"
    assert "50%" in SeedEval(seed).render()


@pytest.mark.parametrize("name", ["regraded", "regraded_at_8"])
def test_refuses_a_regraded_folder(tmp_path, tasks_file, name):
    """A regraded/ folder holds only grades (no trace, patch or run_info): judge the run folder, which reads them."""
    run = tmp_path / "run" / name
    run.mkdir(parents=True)
    with pytest.raises(ValueError, match="run folder"):
        DossierBuilder(run, {})
