"""Task sources: where a set of tasks, their snapshots and their wheel rules come from.

A TaskSource bundles everything the harness needs per source (public dev tasks now; OOD-45 next), so scripts take
`--source <name>` instead of separate file/folder/wheel flags. Held-out sources must never be used to tune prompts
(make_task_set.py refuses them).
"""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from common.constants import COMPETITION_WHEELS_DIR, PUBLIC_SNAPSHOTS_DIR, PUBLIC_TASKS_FILE, SANDBOX_SCRIPTS_DIR
from common.repo_utils import as_bool, read_id_file
from local_eval import constants as C


@dataclass(frozen=True)
class WheelPolicy:
    """Per-source wheel-selection rules used by WheelSetBuilder."""

    own_package: dict[str, str] = field(default_factory=dict)
    """repo -> its own released package: never installed (would shadow the patched code in /workspace)."""
    only_for: dict[str, frozenset[str]] = field(default_factory=dict)
    """package -> repos allowed to get it (test servers such as httpbin)."""
    from_image: frozenset[str] = C.KEEP_FROM_IMAGE
    """provided by the sandbox image; never taken from the wheel pool."""
    exclude_from_base: frozenset[str] = frozenset()
    """never in the base set when only available as a fallback wheel (still allowed via snapshot picks / pins)."""
    pins: dict[str, dict[str, str]] = field(default_factory=dict)
    """task -> {package: version} calibration pins."""
    needs_py312: frozenset[str] = frozenset()
    """tasks that only pass on Python 3.12 (the image is 3.13): excluded."""
    async_tests: frozenset[str] = frozenset()
    """tasks whose hidden tests are `async def` without a plugin: get the async shim wheel."""
    fixed_sets: dict[str, tuple[str, ...]] = field(default_factory=dict)
    """repo -> exact wheel file names (a pre-validated environment, e.g. OOD-45): used as is, no selection."""


@lru_cache(maxsize=8)
def _parse_tasks(tasks_file: Path, mtime: float) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for line in tasks_file.read_text().splitlines():
        if line.strip():
            t = json.loads(line)
            out[t["instance_id"]] = t
    return out


@dataclass(frozen=True)
class TaskSource:
    name: str
    tasks_file: Path
    snapshots_dir: Path
    wheel_policy: WheelPolicy
    calibration: str                     # calibrate.py run name that defines which tasks are usable
    held_out: bool = False               # True: evaluation only, never tune on it
    primary_wheels_dir: Path = COMPETITION_WHEELS_DIR        # preferred in the base set
    fallback_wheel_dirs: tuple[Path, ...] = (C.EXTRA_WHEELS_DIR,)  # used when the primary pool lacks a package
    reference_gold_csv: Path | None = None   # an independent sandbox's gold-patch results, compared by calibrate.py
    sandbox_dir: Path = SANDBOX_SCRIPTS_DIR  # holds the harness's container setup.py (same script for every source)

    @property
    def wheel_pool_dirs(self) -> tuple[Path, ...]:
        return (self.primary_wheels_dir, *self.fallback_wheel_dirs)

    def snapshot(self, task_id: str) -> Path:
        return self.snapshots_dir / f"{task_id}.tgz"

    def raw_tasks(self) -> dict[str, dict]:
        """Tasks as plain dicts by id (includes the answers: analysis only, never agent-visible). Parsed once."""
        return _parse_tasks(self.tasks_file, self.tasks_file.stat().st_mtime)

    def resolve_ids(self, spec: list[str]) -> list[str]:
        """Ids from a mix of ids, id files (one per line, `#` comments) or 'all' (file order). Unknown ids raise."""
        known = self.raw_tasks()
        if spec == ["all"]:
            return list(known)
        ids: list[str] = []
        for s in spec:
            ids += read_id_file(Path(s)) if Path(s).is_file() else [s]
        missing = sorted(set(ids) - set(known))
        if missing:
            raise ValueError(f"unknown task ids for source {self.name!r}: {missing}")
        return ids

    def load_tasks(self, spec: list[str]) -> list:
        """swegemma Task objects for the given ids, in the requested order."""
        from swegemma.models import load_tasks
        ids = self.resolve_ids(spec)
        by_id = {t.instance_id: t for t in load_tasks(self.tasks_file)}
        return [by_id[i] for i in ids]

    def calibrated_ids(self, calibration: str | None = None) -> set[str]:
        """Tasks whose reference patch resolves and no-op patch does not, in this (or the given) calibration run."""
        path = C.CALIBRATION_DIR / (calibration or self.calibration) / C.CALIBRATION_RESULTS
        return {r["instance_id"] for r in csv.DictReader(open(path)) if as_bool(r["calibrated"])}

    def reference_gold(self) -> dict[str, bool]:
        """task -> did the reference patch pass in the independent sandbox ({} if this source has none)."""
        if self.reference_gold_csv is None or not self.reference_gold_csv.exists():
            return {}
        return {r["instance_id"]: as_bool(r[C.ZK_GOLD_COLUMN]) for r in csv.DictReader(open(self.reference_gold_csv))}


PUBLIC = TaskSource(
    name="public",
    tasks_file=PUBLIC_TASKS_FILE,
    snapshots_dir=PUBLIC_SNAPSHOTS_DIR,
    wheel_policy=WheelPolicy(
        own_package={"fastapi/fastapi": "fastapi", "Textualize/rich": "rich", "psf/requests": "requests",
                     "encode/httpx": "httpx"},
        only_for={"pytest_httpbin": frozenset({"psf/requests"}), "httpbin": frozenset({"psf/requests"}),
                  "flasgger": frozenset({"psf/requests"}), "brotlicffi": frozenset({"psf/requests", "encode/httpx"}),
                  "brotli": frozenset({"encode/httpx"}), "zstandard": frozenset({"encode/httpx"})},
        exclude_from_base=frozenset({"pygments"}),
        pins={  # Zbigniew Kirchner's calibrated sandbox
            "rich_3064": {"pygments": "2.15.1"}, "rich_3130": {"pygments": "2.15.1"},
            "rich_3296": {"pygments": "2.16.1"}, "rich_3469": {"pygments": "2.18.0"},
            "rich_3782": {"pygments": "2.19.2"}, "rich_4070": {"pygments": "2.19.2"},
            "rich_4079": {"pygments": "2.20.0"},
            "requests_6589": {"werkzeug": "2.3.8", "flask": "2.3.3"},
            "requests_6592": {"werkzeug": "2.3.8", "flask": "2.3.3"},
            "requests_6629": {"werkzeug": "2.3.8", "flask": "2.3.3"},
        },
        needs_py312=frozenset({"requests_6757", "rich_3472"}),
        async_tests=frozenset({"fastapi_15745", "fastapi_15763", "fastapi_15785"}),
    ),
    calibration=C.DEFAULT_CALIBRATION,
    reference_gold_csv=C.ZK_GOLD_CHECK_CSV,
)

SOURCES: dict[str, TaskSource] = {PUBLIC.name: PUBLIC}

# Other sources register themselves; imported last because they build on the classes above.
from local_eval.sources.ood45 import OOD45  # noqa: E402

SOURCES[OOD45.name] = OOD45


def get_source(name: str) -> TaskSource:
    return SOURCES[name]
