"""Spec for task sources (src/local_eval/task_source.py). Synthetic tasks only."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from local_eval.task_source import PUBLIC, TaskSource, WheelPolicy, get_source


def make_source(tmp_path: Path, ids: list[str], held_out: bool = False) -> TaskSource:
    tasks = tmp_path / "tasks.jsonl"
    tasks.write_text("".join(json.dumps({"instance_id": i, "repo": "o/r"}) + "\n" for i in ids))
    return TaskSource(name="toy", tasks_file=tasks, snapshots_dir=tmp_path / "snaps",
                      wheel_policy=WheelPolicy(), calibration="toy_cal", held_out=held_out)


def test_resolve_ids_from_ids_and_files_with_comments(tmp_path: Path) -> None:
    src = make_source(tmp_path, ["a_1", "b_2", "c_3"])
    f = tmp_path / "set.txt"
    f.write_text("# header\nb_2  # repo hard\n\nc_3\n")
    assert src.resolve_ids(["a_1", str(f)]) == ["a_1", "b_2", "c_3"]


def test_resolve_all_keeps_file_order(tmp_path: Path) -> None:
    src = make_source(tmp_path, ["z_9", "a_1"])
    assert src.resolve_ids(["all"]) == ["z_9", "a_1"]


def test_unknown_ids_raise(tmp_path: Path) -> None:
    src = make_source(tmp_path, ["a_1"])
    with pytest.raises(ValueError, match="unknown task ids"):
        src.resolve_ids(["a_1", "nope_0"])


def test_snapshot_path(tmp_path: Path) -> None:
    src = make_source(tmp_path, ["a_1"])
    assert src.snapshot("a_1") == tmp_path / "snaps" / "a_1.tgz"


def test_raw_tasks_by_id(tmp_path: Path) -> None:
    src = make_source(tmp_path, ["a_1"])
    assert src.raw_tasks()["a_1"]["repo"] == "o/r"


def test_wheel_policy_defaults_and_public_entries() -> None:
    empty = WheelPolicy()
    assert empty.pins == {} and empty.own_package == {}
    assert PUBLIC.wheel_policy.own_package["Textualize/rich"] == "rich"
    assert "requests_6757" in PUBLIC.wheel_policy.needs_py312
    assert not PUBLIC.held_out


def test_get_source() -> None:
    assert get_source("public") is PUBLIC
    with pytest.raises(KeyError):
        get_source("nope")


def test_calibrated_ids_and_reference(tmp_path: Path, monkeypatch) -> None:
    from local_eval import constants as C
    monkeypatch.setattr(C, "CALIBRATION_DIR", tmp_path)
    (tmp_path / "toy_cal").mkdir()
    (tmp_path / "toy_cal" / C.CALIBRATION_RESULTS).write_text("instance_id,calibrated\na_1,True\nb_2,False\n")
    src = make_source(tmp_path, ["a_1", "b_2"])
    assert src.calibrated_ids() == {"a_1"}
    assert src.reference_gold() == {}
