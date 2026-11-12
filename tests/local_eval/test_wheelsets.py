"""Spec for per-task wheel sets (src/local_eval/wheelsets.py). Fake wheels and snapshots only."""

from __future__ import annotations

import io
import json
import tarfile
import zipfile
from pathlib import Path

import pytest

from local_eval.task_source import TaskSource, WheelPolicy
from local_eval.wheelsets import WheelSetBuilder, wheel_fits


def fake_wheel(folder: Path, name: str, version: str, tag: str = "py3-none-any", requires: list[str] = ()) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{name}-{version}-{tag}.whl"
    with zipfile.ZipFile(path, "w") as z:
        meta = f"Metadata-Version: 2.1\nName: {name}\nVersion: {version}\n" + "".join(f"Requires-Dist: {r}\n" for r in requires)
        z.writestr(f"{name}-{version}.dist-info/METADATA", meta)
    return path


def fake_snapshot(path: Path, pyproject: str | None) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(path, "w:gz") as t:
        if pyproject is not None:
            data = pyproject.encode()
            info = tarfile.TarInfo("./pyproject.toml")
            info.size = len(data)
            t.addfile(info, io.BytesIO(data))
    return path


@pytest.fixture
def env(tmp_path: Path):
    comp, extra = tmp_path / "comp", tmp_path / "extra"
    fake_wheel(comp, "click", "8.1.0")
    fake_wheel(comp, "click", "8.2.0")
    fake_wheel(extra, "click", "9.0.0")          # competition wheel wins in the base set
    fake_wheel(extra, "dirty_equals", "0.9.0")    # only in extra -> newest extra
    fake_wheel(comp, "rich", "14.0.0")            # the repo's own package -> excluded
    fake_wheel(comp, "pytest", "9.0.0")           # from the image -> excluded
    # exclude_from_base only applies to packages that are NOT in the competition pool (as in the original code)
    fake_wheel(extra, "pygments", "2.19.0")
    fake_wheel(extra, "pygments", "2.15.1")
    fake_wheel(comp, "httpbin", "0.10.0")         # only for another repo -> excluded
    fake_wheel(comp, "anyio", "4.0.0", requires=["sniffio>=1.1"])
    fake_wheel(comp, "anyio", "3.7.0", requires=["sniffio>=1.1"])
    fake_wheel(comp, "sniffio", "1.3.0")
    fake_wheel(comp, "numpy", "2.0.0", tag="cp313-cp313-macosx_11_0_arm64")   # wrong platform -> skipped
    policy = WheelPolicy(
        own_package={"o/rich": "rich"}, only_for={"httpbin": frozenset({"psf/requests"})},
        from_image=frozenset({"pytest"}), exclude_from_base=frozenset({"pygments"}),
        pins={"t_pinned": {"pygments": "2.15.1"}}, needs_py312=frozenset({"t_py312"}),
        async_tests=frozenset({"t_async"}),
    )
    src = TaskSource(name="toy", tasks_file=tmp_path / "tasks.jsonl", snapshots_dir=tmp_path / "snaps",
                     wheel_policy=policy, calibration="c", primary_wheels_dir=comp, fallback_wheel_dirs=(extra,))
    return src, WheelSetBuilder(src, out_root=tmp_path / "out"), tmp_path


def wheels_of(folder: Path) -> dict[str, str]:
    m = json.loads((folder / "manifest.json").read_text())
    return {w.split("-")[0]: w.split("-")[1] for w in m["wheels"]}


def test_base_set_rules(env) -> None:
    src, builder, tmp = env
    got = wheels_of(builder.build("t_1", "o/rich", fake_snapshot(src.snapshot("t_1"), None)))
    assert got == {"click": "8.2.0", "dirty_equals": "0.9.0", "anyio": "4.0.0", "sniffio": "1.3.0"}


def test_snapshot_pyproject_constraint_and_transitive_requires(env) -> None:
    src, builder, _ = env
    snap = fake_snapshot(src.snapshot("t_2"), '[project]\ndependencies = ["anyio<4", "pygments>=2.0"]\n')
    got = wheels_of(builder.build("t_2", "o/rich", snap))
    assert got["anyio"] == "3.7.0" and got["sniffio"] == "1.3.0" and got["pygments"] == "2.19.0"


def test_poetry_caret_dependency(env) -> None:
    src, builder, _ = env
    snap = fake_snapshot(src.snapshot("t_3"), '[tool.poetry.dependencies]\npython = "^3.9"\nclick = "^8.1"\n')
    assert wheels_of(builder.build("t_3", "o/rich", snap))["click"] == "8.2.0"


def test_pins_win(env) -> None:
    src, builder, _ = env
    got = wheels_of(builder.build("t_pinned", "o/rich", fake_snapshot(src.snapshot("t_pinned"), None)))
    assert got["pygments"] == "2.15.1"


def test_needs_py312_raises(env) -> None:
    src, builder, _ = env
    with pytest.raises(RuntimeError, match="Python 3.12"):
        builder.build("t_py312", "o/rich", fake_snapshot(src.snapshot("t_py312"), None))


def test_async_shim_added(env) -> None:
    src, builder, _ = env
    folder = builder.build("t_async", "o/rich", fake_snapshot(src.snapshot("t_async"), None))
    shim = next(folder.glob("swe_async_shim-*.whl"))
    assert "[pytest11]" in zipfile.ZipFile(shim).read("swe_async_shim-0.1.dist-info/entry_points.txt").decode()


def test_wheel_fits() -> None:
    assert wheel_fits(Path("a-1-py3-none-any.whl"))
    assert wheel_fits(Path("a-1-cp313-cp313-manylinux_2_17_x86_64.whl"))
    assert wheel_fits(Path("a-1-cp38-abi3-manylinux_2_17_x86_64.whl"))
    assert not wheel_fits(Path("a-1-cp312-cp312-manylinux_2_17_x86_64.whl"))
    assert not wheel_fits(Path("a-1-cp313-cp313-macosx_11_0_arm64.whl"))
