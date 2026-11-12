"""Per-task offline wheel sets for the local Docker sandbox ("scorer-like" environment).

Why: in Docker mode the harness unpacks EVERY small wheel of `wheels_dir` into the container's site-packages (newest
version per package). With the public competition wheels that (a) installs the repo's own released package, which then
shadows the patched code in /workspace, and (b) misses test dependencies (dirty_equals, inline_snapshot, pytest-httpbin,
typing-inspection, ...). So for every task we build a small folder with exactly one wheel per package and point the
harness at it.

Selection follows Zbigniew Kirchner's calibrated sandbox (Apache 2.0; 127/129 public gold patches pass), driven by the
task source's WheelPolicy (local_eval/constants.py):
  1. repo base set: newest competition wheel per package (else newest extra wheel), cp313 / linux x86_64 compatible,
     without the repo's own package, test servers for other repos, image-provided tooling and `exclude_from_base`;
  2. task overrides: newest wheel the snapshot's pyproject.toml allows (+ its Requires-Dist, transitively);
  3. calibration pins;
  4. a pytest plugin shim that runs `async def` tests for the policy's `async_tests`.
Tasks that need Python 3.12 are reported, not built.

Output: data/local_eval/wheelsets/<instance_id>/  (symlinks to the pool + manifest.json)

Usage (harness venv):
    data/local_eval/venv/bin/python src/local_eval/wheelsets.py rich_3905 fastapi_14463 [--source public]
"""

from __future__ import annotations

import json
import re
import shutil
import sys
import tarfile
import tomllib
import zipfile
from functools import cache
from pathlib import Path

from packaging.requirements import Requirement
from packaging.version import InvalidVersion, Version

from local_eval import constants as C
from local_eval.task_source import PUBLIC, SOURCES, TaskSource, get_source

Pool = dict[str, list[tuple[Version, Path]]]


# ---- stateless helpers ---------------------------------------------------------------------------------------------
def norm(name: str) -> str:
    return re.sub(r"[-_.]+", "_", name).lower()


def wheel_fits(wheel: Path, tag: str = C.PYTHON_TAG) -> bool:
    py, abi, plat = wheel.name[:-4].split("-")[-3:]
    if plat != "any" and not ("linux" in plat and "x86_64" in plat):
        return False
    if abi == "abi3":
        return int(py.split(".")[0][2:]) <= int(tag[2:])
    return any(t.startswith("py3") for t in py.split(".")) or tag in py.split(".")


@cache
def wheel_requires(wheel: Path) -> list[str]:
    with zipfile.ZipFile(wheel) as z:
        meta = next(n for n in z.namelist() if n.endswith(".dist-info/METADATA"))
        return [line.split(":", 1)[1].strip() for line in z.read(meta).decode().splitlines()
                if line.startswith("Requires-Dist:")]


def poetry_to_pep440(spec: object) -> str:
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


def write_async_shim_wheel(folder: Path) -> Path:
    """A tiny wheel that registers the async-test pytest plugin."""
    name = C.ASYNC_SHIM_NAME
    path = folder / f"{name}-0.1-py3-none-any.whl"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(f"{name}.py", C.ASYNC_SHIM_SOURCE)
        di = f"{name}-0.1.dist-info/"
        z.writestr(di + "METADATA", f"Metadata-Version: 2.1\nName: {name.replace('_', '-')}\nVersion: 0.1\n")
        z.writestr(di + "WHEEL", "Wheel-Version: 1.0\nGenerator: local\nRoot-Is-Purelib: true\nTag: py3-none-any\n")
        z.writestr(di + "entry_points.txt", f"[pytest11]\n{name} = {name}\n")
        z.writestr(di + "RECORD", "")
    return path


# ---- builder -------------------------------------------------------------------------------------------------------
class WheelSetBuilder:
    """Builds one wheel folder per task from the source's wheel pool and policy."""

    def __init__(self, source: TaskSource, out_root: Path = C.WHEELSETS_DIR) -> None:
        self.source = source
        self.policy = source.wheel_policy
        self.out_root = out_root
        self._pool: Pool | None = None

    @property
    def pool(self) -> Pool:
        if self._pool is None:
            pool: Pool = {}
            for d in self.source.wheel_pool_dirs:
                for w in d.glob("*.whl"):
                    name, ver = w.name.split("-")[:2]
                    try:
                        pool.setdefault(norm(name), []).append((Version(ver), w))
                    except InvalidVersion:
                        continue
            self._pool = pool
        return self._pool

    def _blocked(self, name: str, repo: str) -> bool:
        p = self.policy
        return (name == p.own_package.get(repo) or name in p.from_image
                or (name in p.only_for and repo not in p.only_for[name]))

    def base_set(self, repo: str) -> dict[str, Path]:
        chosen: dict[str, Path] = {}
        for name, options in self.pool.items():
            options = [(v, w) for v, w in options if wheel_fits(w)]
            if not options or self._blocked(name, repo):
                continue
            from_primary = [(v, w) for v, w in options if w.parent == self.source.primary_wheels_dir]
            if from_primary:
                chosen[name] = max(from_primary)[1]
            elif name not in self.policy.exclude_from_base:
                chosen[name] = max(options)[1]
        return chosen

    def snapshot_picks(self, pyproject: dict, repo: str, chosen: dict[str, Path]) -> dict[str, Path]:
        """Newest pool wheel the snapshot's pyproject allows, plus its requirements, transitively."""
        queue = list(pyproject.get("project", {}).get("dependencies", []))
        queue += [n + poetry_to_pep440(s) for n, s in pyproject.get("tool", {}).get("poetry", {}).get("dependencies", {}).items()
                  if n != "python"]
        picks: dict[str, Path] = {}
        seen: set[str] = set()
        while queue:
            try:
                req = Requirement(queue.pop(0))
            except Exception:
                continue
            key = norm(req.name)
            if key in seen or self._blocked(key, repo) or (req.marker and not req.marker.evaluate({"extra": ""})):
                continue
            seen.add(key)
            options = [(v, w) for v, w in self.pool.get(key, [])
                       if wheel_fits(w) and req.specifier.contains(v, prereleases=True)]
            if options:
                best = max(options)[1]
                if best != chosen.get(key):
                    picks[key] = best
                queue += wheel_requires(best)
        return picks

    def build(self, task_id: str, repo: str, snapshot: Path) -> Path:
        """Build (or rebuild) the wheel set for one task. Returns its folder."""
        if task_id in self.policy.needs_py312:
            raise RuntimeError(f"{task_id} needs Python 3.12; the local Docker image is 3.13 (excluded)")
        folder = self.out_root / task_id
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir(parents=True)
        if repo in self.policy.fixed_sets:
            return self._build_fixed(folder, task_id, repo)
        chosen = self.base_set(repo)
        chosen.update(self.snapshot_picks(snapshot_pyproject(snapshot), repo, chosen))
        for name, ver in self.policy.pins.get(task_id, {}).items():
            chosen[name] = next(w for v, w in self.pool[name] if str(v) == ver and wheel_fits(w))
        for w in chosen.values():
            (folder / w.name).symlink_to(w.resolve())
        if task_id in self.policy.async_tests:
            write_async_shim_wheel(folder)
        manifest = {"task": task_id, "repo": repo, "python": C.PYTHON_TAG,
                    "wheels": sorted(w.name for w in folder.glob("*.whl"))}
        (folder / "manifest.json").write_text(json.dumps(manifest, indent=2))
        return folder


    def _build_fixed(self, folder: Path, task_id: str, repo: str) -> Path:
        """A pre-validated environment: link exactly the listed wheels from the primary wheel folder."""
        for name in self.policy.fixed_sets[repo]:
            src = self.source.primary_wheels_dir / name
            if not src.exists():
                raise FileNotFoundError(f"{task_id}: wheel {name} of the fixed set for {repo} is missing in {src.parent}")
            (folder / name).symlink_to(src.resolve())
        manifest = {"task": task_id, "repo": repo, "python": C.PYTHON_TAG, "fixed_set": True,
                    "wheels": sorted(self.policy.fixed_sets[repo])}
        (folder / "manifest.json").write_text(json.dumps(manifest, indent=2))
        return folder


def main() -> int:
    import argparse
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("tasks", nargs="*", default=["rich_3905"])
    ap.add_argument("--source", default=PUBLIC.name, choices=sorted(SOURCES))
    args = ap.parse_args()
    source = get_source(args.source)
    builder = WheelSetBuilder(source)
    tasks = source.raw_tasks()
    for tid in args.tasks:
        f = builder.build(tid, tasks[tid]["repo"], source.snapshot(tid))
        m = json.loads((f / "manifest.json").read_text())
        print(f"{tid}: {len(m['wheels'])} wheels -> {f}")
        print("  ", ", ".join(w.split("-")[0] + "=" + w.split("-")[1] for w in m["wheels"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
