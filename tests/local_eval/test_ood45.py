"""Spec for the OOD-45 source adapter (src/local_eval/sources/ood45.py) and fixed wheel sets. Synthetic data only."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

import pytest

from local_eval.sources import ood45
from local_eval.task_source import TaskSource, WheelPolicy
from local_eval.wheelsets import WheelSetBuilder

RAW = {
    "instance_id": "pkg_1", "repo": "org/pkg", "base_commit": "abc", "problem_statement": "Rewritten user report",
    "problem_statement_original": "PR body with the fix", "patch": "--- a/x.py\n+++ b/x.py\n", "test_patch": "t",
    "FAIL_TO_PASS": ["tests/test_x.py::test_a"], "PASS_TO_PASS": [], "created_at": "2026-09-20", "hints_text": "",
    "env_overlay": ["plugin:pytest-asyncio"], "interface_hint": True, "spec_added": False, "excluded": False,
    "license": "MIT", "problem_statement_rewritten": True,
}


def test_convert_keeps_swegemma_fields_and_rewritten_statement(tmp_path: Path) -> None:
    raw = tmp_path / "raw_tasks.jsonl"
    raw.write_text(json.dumps(RAW) + "\n")
    out, flags = tmp_path / "tasks.jsonl", tmp_path / "flags.json"
    ood45.convert(raw, out, flags)
    row = json.loads(out.read_text())
    assert row["problem_statement"] == "Rewritten user report"            # g1: never the original text
    assert "problem_statement_original" not in row and "env_overlay" not in row
    assert set(row) <= ood45.SWEGEMMA_FIELDS
    f = json.loads(flags.read_text())["pkg_1"]
    assert f["env_overlay"] == ["plugin:pytest-asyncio"] and f["interface_hint"] is True


def test_convert_skips_excluded(tmp_path: Path) -> None:
    raw = tmp_path / "raw.jsonl"
    raw.write_text(json.dumps(RAW) + "\n" + json.dumps({**RAW, "instance_id": "pkg_2", "excluded": True}) + "\n")
    ood45.convert(raw, tmp_path / "t.jsonl", tmp_path / "f.json")
    assert [json.loads(line)["instance_id"] for line in (tmp_path / "t.jsonl").read_text().splitlines()] == ["pkg_1"]


def test_manifest_key_is_repo_name() -> None:
    assert ood45.manifest_key("posit-dev/great-tables") == "great-tables"


def _wheel(folder: Path, name: str) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    p = folder / name
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("x.dist-info/METADATA", "Metadata-Version: 2.1\nName: x\nVersion: 1\n")
    return p


def test_fixed_wheel_set_links_exactly_the_manifest(tmp_path: Path) -> None:
    house = tmp_path / "house"
    for n in ("a-1.0-py3-none-any.whl", "b-2.0-py3-none-any.whl", "c-3.0-py3-none-any.whl"):
        _wheel(house, n)
    policy = WheelPolicy(fixed_sets={"org/pkg": ("a-1.0-py3-none-any.whl", "c-3.0-py3-none-any.whl")})
    src = TaskSource(name="toy", tasks_file=tmp_path / "t.jsonl", snapshots_dir=tmp_path, wheel_policy=policy,
                     calibration="c", held_out=True, primary_wheels_dir=house, fallback_wheel_dirs=())
    folder = WheelSetBuilder(src, out_root=tmp_path / "out").build("pkg_1", "org/pkg", tmp_path / "none.tgz")
    assert sorted(p.name for p in folder.glob("*.whl")) == ["a-1.0-py3-none-any.whl", "c-3.0-py3-none-any.whl"]
    assert json.loads((folder / "manifest.json").read_text())["fixed_set"] is True


def test_fixed_wheel_set_missing_wheel_raises(tmp_path: Path) -> None:
    policy = WheelPolicy(fixed_sets={"org/pkg": ("missing-1.0-py3-none-any.whl",)})
    src = TaskSource(name="toy", tasks_file=tmp_path / "t.jsonl", snapshots_dir=tmp_path, wheel_policy=policy,
                     calibration="c", primary_wheels_dir=tmp_path, fallback_wheel_dirs=())
    with pytest.raises(FileNotFoundError, match="missing-1.0"):
        WheelSetBuilder(src, out_root=tmp_path / "out").build("pkg_1", "org/pkg", tmp_path / "none.tgz")


def test_ood45_source_is_held_out() -> None:
    assert ood45.OOD45.held_out is True
