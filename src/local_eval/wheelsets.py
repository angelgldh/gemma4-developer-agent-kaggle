"""Per-task offline wheel sets for the local Docker sandbox ("scorer-like" environment).

Why: in Docker mode the harness unpacks EVERY small wheel of `wheels_dir` into the container's site-packages (newest
version per package). With the public competition wheels that (a) installs the repo's own released package, which then
shadows the patched code in /workspace, and (b) misses test dependencies (dirty_equals, inline_snapshot, pytest-httpbin,
typing-inspection, ...). So for every task we build a small folder with exactly one wheel per package and point the
harness at it.

Selection follows Zbigniew Kirchner's calibrated sandbox (Apache 2.0; 127/129 public gold patches pass):
  1. repo base set: newest competition wheel per package (else newest extra wheel), cp313 / linux x86_64 compatible,
     without the repo's own package, without repo-specific test servers for other repos, without pygments;
  2. task overrides: newest wheel the snapshot's pyproject.toml allows (+ its Requires-Dist, transitively);
  3. calibration pins for 10 tasks (pygments / flask / werkzeug versions);
  4. a pytest plugin shim that runs `async def` tests for 3 fastapi tasks.
pytest 8.4.2 and pytest-timeout 2.1.0 come from the image itself. Tasks that need Python 3.12 are reported, not built.

Sources: data/wheels (competition) + data/local_eval/zk_wheels (zbigniewkirchner/gemma-4-agent-local-eval-wheels).
Output: data/local_eval/wheelsets/<instance_id>/  (symlinks to the pool + manifest.json)
"""

from __future__ import annotations

import io
import json
import re
import shutil
import tarfile
import tomllib
import zipfile
from pathlib import Path

from packaging.requirements import Requirement
from packaging.version import InvalidVersion, Version

REPO_ROOT = Path(__file__).resolve().parents[2]
COMP_WHEELS = REPO_ROOT / "data" / "wheels"
EXTRA_WHEELS = REPO_ROOT / "data" / "local_eval" / "zk_wheels"
OUT = REPO_ROOT / "data" / "local_eval" / "wheelsets"
TAG = "cp313"

OWN = {"fastapi/fastapi": "fastapi", "Textualize/rich": "rich", "psf/requests": "requests", "encode/httpx": "httpx"}
ONLY_FOR = {"pytest_httpbin": {"psf/requests"}, "httpbin": {"psf/requests"}, "flasgger": {"psf/requests"},
            "brotlicffi": {"psf/requests", "encode/httpx"}, "brotli": {"encode/httpx"}, "zstandard": {"encode/httpx"}}
FROM_IMAGE = {"pytest", "pytest_timeout", "pluggy", "iniconfig", "packaging", "setuptools", "wheel", "pip"}
CALIBRATION = {
    "rich_3064": {"pygments": "2.15.1"}, "rich_3130": {"pygments": "2.15.1"}, "rich_3296": {"pygments": "2.16.1"},
    "rich_3469": {"pygments": "2.18.0"}, "rich_3782": {"pygments": "2.19.2"}, "rich_4070": {"pygments": "2.19.2"},
    "rich_4079": {"pygments": "2.20.0"},
    "requests_6589": {"werkzeug": "2.3.8", "flask": "2.3.3"}, "requests_6592": {"werkzeug": "2.3.8", "flask": "2.3.3"},
    "requests_6629": {"werkzeug": "2.3.8", "flask": "2.3.3"},
}
NEEDS_PY312 = {"requests_6757", "rich_3472"}
ASYNC_TESTS = {"fastapi_15745", "fastapi_15763", "fastapi_15785"}

ASYNC_SHIM = '''import asyncio, inspect
import pytest


@pytest.hookimpl(tryfirst=True)
def pytest_pyfunc_call(pyfuncitem):
    if inspect.iscoroutinefunction(pyfuncitem.obj):
        asyncio.run(pyfuncitem.obj(**{a: pyfuncitem.funcargs[a] for a in pyfuncitem._fixtureinfo.argnames}))
        return True
'''


def norm(name: str) -> str:
    return re.sub(r"[-_.]+", "_", name).lower()


def wheel_fits(wheel: Path, tag: str = TAG) -> bool:
    py, abi, plat = wheel.name[:-4].split("-")[-3:]
    if plat != "any" and not ("linux" in plat and "x86_64" in plat):
        return False
    if abi == "abi3":
        return int(py.split(".")[0][2:]) <= int(tag[2:])
    return any(t.startswith("py3") for t in py.split(".")) or tag in py.split(".")


def _pool() -> dict[str, list[tuple[Version, Path]]]:
    pool: dict[str, list[tuple[Version, Path]]] = {}
    for w in [*COMP_WHEELS.glob("*.whl"), *EXTRA_WHEELS.glob("*.whl")]:
        name, ver = w.name.split("-")[:2]
        try:
            pool.setdefault(norm(name), []).append((Version(ver), w))
        except InvalidVersion:
            continue
    return pool


POOL = _pool()


def _requires(wheel: Path) -> list[str]:
    with zipfile.ZipFile(wheel) as z:
        meta = next(n for n in z.namelist() if n.endswith(".dist-info/METADATA"))
        return [l.split(":", 1)[1].strip() for l in z.read(meta).decode().splitlines() if l.startswith("Requires-Dist:")]


def base_set(repo: str) -> dict[str, Path]:
    chosen: dict[str, Path] = {}
    for name, options in POOL.items():
        options = [(v, w) for v, w in options if wheel_fits(w)]
        if not options or name == OWN[repo] or name in FROM_IMAGE or (name in ONLY_FOR and repo not in ONLY_FOR[name]):
            continue
        from_comp = [(v, w) for v, w in options if w.parent == COMP_WHEELS]
        if from_comp:
            chosen[name] = max(from_comp)[1]
        elif name != "pygments":
            chosen[name] = max(options)[1]
    return chosen


def _poetry_to_pep440(spec: object) -> str:
    spec = spec if isinstance(spec, str) else (spec or {}).get("version", "") if isinstance(spec, dict) else ""
    m = re.fullmatch(r"\^(\d+)(\.\d+)?(\.\d+)?", spec.strip())
    return f">={spec.strip()[1:]},<{int(m.group(1)) + 1}" if m else ("" if spec.strip() == "*" else spec)


def snapshot_pyproject(snapshot: Path) -> dict:
    with tarfile.open(snapshot) as t:
        for name in ("./pyproject.toml", "pyproject.toml"):
            try:
                f = t.extractfile(name)
            except KeyError:
                continue
            if f:
                return tomllib.loads(f.read().decode())
    return {}


def snapshot_picks(pyproject: dict, repo: str, chosen: dict[str, Path]) -> dict[str, Path]:
    """Newest pool wheel the snapshot's pyproject allows, plus its requirements, transitively."""
    queue = list(pyproject.get("project", {}).get("dependencies", []))
    queue += [n + _poetry_to_pep440(s) for n, s in pyproject.get("tool", {}).get("poetry", {}).get("dependencies", {}).items() if n != "python"]
    picks, seen = {}, set()
    while queue:
        try:
            req = Requirement(queue.pop(0))
        except Exception:
            continue
        key = norm(req.name)
        if key in seen or key == OWN.get(repo) or key in FROM_IMAGE or (req.marker and not req.marker.evaluate({"extra": ""})):
            continue
        seen.add(key)
        options = [(v, w) for v, w in POOL.get(key, []) if wheel_fits(w) and req.specifier.contains(v, prereleases=True)
                   and not (key in ONLY_FOR and repo not in ONLY_FOR[key])]
        if options:
            best = max(options)[1]
            if best != chosen.get(key):
                picks[key] = best
            queue += _requires(best)
    return picks


def _write_shim_wheel(folder: Path) -> Path:
    """A tiny wheel that registers the async-test pytest plugin."""
    path = folder / "swe_async_shim-0.1-py3-none-any.whl"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("swe_async_shim.py", ASYNC_SHIM)
        di = "swe_async_shim-0.1.dist-info/"
        z.writestr(di + "METADATA", "Metadata-Version: 2.1\nName: swe-async-shim\nVersion: 0.1\n")
        z.writestr(di + "WHEEL", "Wheel-Version: 1.0\nGenerator: local\nRoot-Is-Purelib: true\nTag: py3-none-any\n")
        z.writestr(di + "entry_points.txt", "[pytest11]\nswe_async_shim = swe_async_shim\n")
        z.writestr(di + "RECORD", "")
    return path


def build(task_id: str, repo: str, snapshot: Path, out_root: Path = OUT) -> Path:
    """Build (or rebuild) the wheel set for one task. Returns its folder."""
    if task_id in NEEDS_PY312:
        raise RuntimeError(f"{task_id} needs Python 3.12; the local Docker image is 3.13 (excluded)")
    folder = out_root / task_id
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    chosen = base_set(repo)
    chosen.update(snapshot_picks(snapshot_pyproject(snapshot), repo, chosen))
    for name, ver in CALIBRATION.get(task_id, {}).items():
        chosen[name] = next(w for v, w in POOL[name] if str(v) == ver and wheel_fits(w))
    for w in chosen.values():
        (folder / w.name).symlink_to(w.resolve())
    if task_id in ASYNC_TESTS:
        _write_shim_wheel(folder)
    manifest = {"task": task_id, "repo": repo, "python": TAG, "wheels": sorted(w.name for w in folder.glob("*.whl"))}
    (folder / "manifest.json").write_text(json.dumps(manifest, indent=2))
    return folder


if __name__ == "__main__":
    import sys
    tasks = {json.loads(l)["instance_id"]: json.loads(l) for l in open(REPO_ROOT / "data" / "tasks.jsonl")}
    for tid in sys.argv[1:] or ["rich_3905"]:
        f = build(tid, tasks[tid]["repo"], REPO_ROOT / "data" / "snapshots" / f"{tid}.tgz")
        m = json.loads((f / "manifest.json").read_text())
        print(f"{tid}: {len(m['wheels'])} wheels -> {f}")
        print("  ", ", ".join(w.split("-")[0] + "=" + w.split("-")[1] for w in m["wheels"]))
