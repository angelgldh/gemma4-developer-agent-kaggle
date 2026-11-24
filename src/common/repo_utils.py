"""Stateless helpers shared by `utils` (.venv) and `local_eval` (harness venv). Standard library only."""

from __future__ import annotations

import hashlib
import re
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

from common.constants import (
    EVAL_CONFIG_NAMES,
    KAGGLE_DEBUG_SUBDIR,
    PATCHES_SUBDIR,
    REGRADED_SUBDIR,
    REPO_ROOT,
    SNAPSHOTS_SUBDIR,
    TASK_RESULTS_SUBDIR,
    TEST_OUTPUTS_SUBDIR,
)


# ---- git / provenance ----------------------------------------------------------------------------------------------
def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=REPO_ROOT, capture_output=True, text=True).stdout.strip()


def git_state() -> dict:
    return {"git_commit": git("rev-parse", "--short", "HEAD"), "git_dirty": bool(git("status", "--porcelain"))}


def now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S%z")


def sha256s(folder: Path) -> dict[str, str]:
    """Short sha256 per file (streamed, so multi-GB adapters do not load into memory)."""
    out = {}
    for p in sorted(Path(folder).rglob("*")):
        if p.is_file():
            with open(p, "rb") as f:
                out[str(p.relative_to(folder))] = hashlib.file_digest(f, "sha256").hexdigest()[:12]
    return out


# ---- file formats ------------------------------------------------------------------------------------------------
def read_id_file(path: Path) -> list[str]:
    """Task ids, one per line; `#` starts a comment; blank lines ignored."""
    return [line.split("#")[0].strip() for line in Path(path).read_text().splitlines() if line.split("#")[0].strip()]


def diff_files(diff: str) -> list[str]:
    """Files a unified diff changes, in order: `diff --git a/x b/<file>` headers and `+++ b/<file>` lines (binary
    files such as a core dump have only the header)."""
    found = re.findall(r"^(?:diff --git a/\S+ b/(\S+)|\+\+\+ b/(\S+))", diff or "", re.M)
    return list(dict.fromkeys(a or b for a, b in found))


def as_bool(cell: object) -> bool:
    """Read back a bool written to CSV by RunRecorder ('True' / 'False' / '')."""
    return str(cell) == "True"


def eval_section(data: object) -> dict:
    """The budgets mapping of an eval_config.yaml (accepts both `evaluation: {...}` and a bare mapping)."""
    data = data or {}
    return data.get("evaluation", data) if isinstance(data, dict) else {}


def find_eval_config(bundle: Path) -> Path | None:
    return next((bundle / n for n in EVAL_CONFIG_NAMES if (bundle / n).is_file()), None)


# ---- run folders ----------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class RunLayout:
    """Where a run's files live: Kaggle debug runs nest them under debug_out/, local runs do not."""

    run: Path
    base: Path

    @classmethod
    def of(cls, run: Path) -> RunLayout:
        run = Path(run).resolve()
        kaggle = run / KAGGLE_DEBUG_SUBDIR
        return cls(run, kaggle if kaggle.is_dir() else run)

    @property
    def summary_csv(self) -> Path:
        return self.base / "summary.csv"

    @property
    def patches_dir(self) -> Path:
        return self.base / PATCHES_SUBDIR

    @property
    def regraded_dir(self) -> Path:
        return self.run / REGRADED_SUBDIR

    def task_result(self, task_id: str) -> Path:
        """Local runs only: the full TaskResult JSON (includes the grading test_output)."""
        return self.base / TASK_RESULTS_SUBDIR / f"{task_id}.json"

    def regraded_test_output(self, task_id: str) -> Path:
        return self.regraded_dir / TEST_OUTPUTS_SUBDIR / f"{task_id}.txt"

    def snapshots(self, task_id: str) -> list[tuple[float, Path]]:
        """Ladder runs: (seconds since the agent started, patch file) of every snapshot, in time order."""
        d = self.base / SNAPSHOTS_SUBDIR / task_id
        found = []
        for f in d.glob("*.patch") if d.is_dir() else []:
            try:
                found.append((float(f.stem), f))
            except ValueError:
                continue
        return sorted(found)

    def has_snapshots(self, task_id: str) -> bool:
        return bool(self.snapshots(task_id))

    def patch_at(self, task_id: str, seconds: float, duration: float | None = None) -> str:
        """The patch the agent had at `seconds`: the final patch once the agent had finished, else the latest
        snapshot taken at or before `seconds` ("" before the first one)."""
        if duration is not None and seconds >= duration:
            final = self.patches_dir / f"{task_id}.patch"
            return final.read_text() if final.exists() else ""
        before = [f for t, f in self.snapshots(task_id) if t <= seconds]
        return before[-1].read_text() if before else ""

    def trace(self, task_id: str) -> Path:
        return self.run / "results" / "traces" / f"trace_{task_id}.json"
