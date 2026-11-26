"""Spec for task-set building (src/local_eval/make_task_set.py). Synthetic tasks only."""

from __future__ import annotations

from collections import Counter

import pytest

from local_eval.make_task_set import TaskSetBuilder, difficulty


def patch(files: int, lines: int) -> str:
    out = []
    for f in range(files):
        out.append(f"--- a/f{f}.py\n+++ b/f{f}.py\n@@ -1 +1 @@\n")
        out += ["+x\n"] * (lines // files)
    return "".join(out)


def tasks() -> dict[str, dict]:
    out = {}
    for repo in ("a/a", "b/b"):
        for i, (files, lines) in enumerate([(1, 4), (1, 6), (2, 30), (3, 50), (6, 200), (8, 300)] * 2):
            tid = f"{repo[0]}_{i}"
            out[tid] = {"instance_id": tid, "repo": repo, "patch": patch(files, lines), "problem_statement": "x" * 200}
    out["a_short"] = {"instance_id": "a_short", "repo": "a/a", "patch": patch(1, 2), "problem_statement": "tiny"}
    return out


def test_difficulty_buckets() -> None:
    assert difficulty(patch(1, 4)) == "easy"
    assert difficulty(patch(2, 30)) == "medium"
    assert difficulty(patch(6, 200)) == "hard"


def test_stratified_deterministic_and_filters() -> None:
    t = tasks()
    calibrated = set(t) - {"b_0"}
    b = TaskSetBuilder(t, calibrated, seed=0, min_chars=150)
    picked = b.pick(12)
    assert picked == TaskSetBuilder(t, calibrated, seed=0, min_chars=150).pick(12)   # same seed -> same set
    assert "b_0" not in picked and "a_short" not in picked                            # uncalibrated / too short
    assert len(set(picked)) == 12
    assert Counter(t[i]["repo"] for i in picked) == {"a/a": 6, "b/b": 6}              # repos balanced
    assert {difficulty(t[i]["patch"]) for i in picked} == {"easy", "medium", "hard"}


def test_include_keeps_existing_set_first() -> None:
    t = tasks()
    b = TaskSetBuilder(t, set(t), seed=0, min_chars=150)
    base = b.pick(4)
    bigger = TaskSetBuilder(t, set(t), seed=0, min_chars=150, include=base).pick(10)
    assert bigger[:4] == base and len(set(bigger)) == 10


def test_include_must_be_eligible() -> None:
    t = tasks()
    with pytest.raises(ValueError, match="not eligible"):
        TaskSetBuilder(t, set(t) - {"a_1"}, include=["a_1"]).pick(3)


# ---- --history buckets (ladder session 3: s3mix8) -------------------------------------------------------------------
def summary_csv(tmp_path, name: str, rows: dict[str, bool]):
    f = tmp_path / f"{name}.csv"
    f.write_text("instance_id,repo,resolved\n" + "".join(f"{t},r,{v}\n" for t, v in rows.items()))
    return f


def test_history_buckets_from_regraded_runs(tmp_path) -> None:
    from local_eval.make_task_set import History
    h = History([summary_csv(tmp_path, "r1", {"a_0": True, "a_1": False, "a_2": True}),
                 summary_csv(tmp_path, "r2", {"a_0": True, "a_1": False, "a_2": False})])
    assert [h.bucket(t) for t in ("a_0", "a_1", "a_2", "a_3")] == ["always", "never_solved", "sometimes", "never_run"]


def test_pick_by_history_fills_each_bucket_quota(tmp_path) -> None:
    from local_eval.make_task_set import History, parse_buckets
    t = tasks()
    hist = History([summary_csv(tmp_path, "r", {"a_0": True, "a_1": False, "a_2": False, "b_0": True,
                                                  "b_1": False, "b_2": True}),
                    summary_csv(tmp_path, "s", {"a_0": False, "b_0": False, "b_2": False})])
    b = TaskSetBuilder(t, set(t), seed=0)
    picked = b.pick_by_history(hist, parse_buckets("sometimes:2,never_run:3,never_solved:1"))
    assert [hist.bucket(x) for x in picked] == ["sometimes"] * 2 + ["never_run"] * 3 + ["never_solved"]
    assert len(set(picked)) == 6
    assert picked == TaskSetBuilder(t, set(t), seed=0).pick_by_history(hist, parse_buckets(
        "sometimes:2,never_run:3,never_solved:1"))                                 # fixed seed


def test_pick_by_history_refuses_a_too_small_bucket_and_bad_specs(tmp_path) -> None:
    from local_eval.make_task_set import History, parse_buckets
    t = tasks()
    hist = History([summary_csv(tmp_path, "r", {"a_0": True})])
    with pytest.raises(ValueError, match="bucket 'always' has 1"):
        TaskSetBuilder(t, set(t)).pick_by_history(hist, {"always": 2})
    with pytest.raises(ValueError, match="bad bucket"):
        parse_buckets("often:2")
