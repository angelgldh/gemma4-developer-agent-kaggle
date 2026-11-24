"""Spec for the patch-over-time snapshots of a ladder run (RunLayout.patch_at): the patch the agent had at second T.

The ladder notebook writes debug_out/snapshots/<task>/<seconds>.patch every ~30 s while the agent works (30-min
ceiling); grading the patch at T = 4/6/8/10 min gives "solved vs time cap" without re-running the agent.
"""

from __future__ import annotations

from pathlib import Path

from common.repo_utils import RunLayout


def make_run(tmp_path: Path) -> Path:
    run = tmp_path / "v8"
    snaps = run / "debug_out" / "snapshots" / "t1"
    snaps.mkdir(parents=True)
    (snaps / "30.patch").write_text("")                      # nothing edited yet
    (snaps / "60.patch").write_text("diff A\n")
    (snaps / "120.5.patch").write_text("diff B\n")
    (run / "debug_out" / "patches").mkdir()
    (run / "debug_out" / "patches" / "t1.patch").write_text("diff FINAL\n")
    return run


def test_patch_at_picks_the_latest_snapshot_before_t(tmp_path: Path) -> None:
    layout = RunLayout.of(make_run(tmp_path))
    assert layout.patch_at("t1", 20, duration=300) == ""       # before the first snapshot: nothing
    assert layout.patch_at("t1", 45, duration=300) == ""
    assert layout.patch_at("t1", 60, duration=300) == "diff A\n"
    assert layout.patch_at("t1", 240, duration=300) == "diff B\n"


def test_patch_at_after_the_agent_finished_is_the_final_patch(tmp_path: Path) -> None:
    layout = RunLayout.of(make_run(tmp_path))
    assert layout.patch_at("t1", 480, duration=300) == "diff FINAL\n"


def test_patch_at_without_snapshots_falls_back_to_the_final_patch_only_after_the_end(tmp_path: Path) -> None:
    run = make_run(tmp_path)
    layout = RunLayout.of(run)
    assert layout.patch_at("missing_task", 480, duration=100) == ""   # no final patch file either
    assert layout.has_snapshots("t1") and not layout.has_snapshots("missing_task")
