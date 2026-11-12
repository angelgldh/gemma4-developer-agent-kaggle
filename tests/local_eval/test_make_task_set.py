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
