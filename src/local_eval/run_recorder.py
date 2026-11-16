"""Run folders: everything a local run (agent run, calibration, re-grade) writes, in one place.

    rec = RunRecorder.create(run_dir, fields=[...])     # fails if the folder exists (runs are never overwritten)
    rec.write_info({...})                               # run_info.json (git commit, settings, ...), merged on each call
    rec.add_row({...})                                  # summary.csv, rewritten after every task (crash-safe)
    rec.save_task(task_id, result_dict, patch)          # task_results/<id>.json + patches/<id>.patch
    rec.save_grade(name, verify_result)                 # test_outputs/<name>.txt
"""

from __future__ import annotations

import csv
import dataclasses
import json
import shutil
from pathlib import Path

from common.constants import PATCHES_SUBDIR, TASK_RESULTS_SUBDIR, TEST_OUTPUTS_SUBDIR


def to_jsonable(obj: object) -> object:
    """Dump a TaskResult (pydantic model, dataclass or plain object) without losing fields."""
    for attr in ("model_dump", "dict"):
        if hasattr(obj, attr):
            try:
                return getattr(obj, attr)()
            except Exception:
                pass
    if dataclasses.is_dataclass(obj):
        return dataclasses.asdict(obj)
    return {k: v for k, v in vars(obj).items() if not k.startswith("_")} if hasattr(obj, "__dict__") else str(obj)


class RunRecorder:
    TASK_RESULTS = TASK_RESULTS_SUBDIR
    PATCHES = PATCHES_SUBDIR
    TEST_OUTPUTS = TEST_OUTPUTS_SUBDIR

    def __init__(self, run_dir: Path, fields: list[str], summary_name: str = "summary.csv") -> None:
        self.run_dir = Path(run_dir)
        self.fields = fields
        self.summary_path = self.run_dir / summary_name
        self.rows: list[dict] = []
        self.info: dict = {}

    @classmethod
    def create(cls, run_dir: Path, fields: list[str], summary_name: str = "summary.csv",
               exist_ok: bool = False) -> RunRecorder:
        run_dir = Path(run_dir)
        if run_dir.exists() and not exist_ok and any(run_dir.iterdir()):
            raise FileExistsError(f"{run_dir} exists; choose another name")
        run_dir.mkdir(parents=True, exist_ok=True)
        return cls(run_dir, fields, summary_name)

    def _dir(self, name: str) -> Path:
        d = self.run_dir / name
        d.mkdir(exist_ok=True)
        return d

    def write_info(self, info: dict) -> None:
        self.info.update(info)
        (self.run_dir / "run_info.json").write_text(json.dumps(self.info, indent=2, default=str))

    def add_row(self, row: dict) -> None:
        self.rows.append(row)
        with open(self.summary_path, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=self.fields, extrasaction="ignore")
            w.writeheader()
            w.writerows(self.rows)

    def save_task(self, task_id: str, result: dict | None = None, patch: str | None = None) -> None:
        if result is not None:
            (self._dir(self.TASK_RESULTS) / f"{task_id}.json").write_text(json.dumps(result, indent=2, default=str))
        if patch is not None:
            patch = patch.strip()
            (self._dir(self.PATCHES) / f"{task_id}.patch").write_text(patch + "\n" if patch else "")

    def save_task_file(self, task_id: str, suffix: str, src: Path) -> None:
        """Copy a per-task side file (e.g. the wheel manifest) to task_results/<id>.<suffix>."""
        shutil.copy(src, self._dir(self.TASK_RESULTS) / f"{task_id}.{suffix}")

    def save_grade(self, name: str, res) -> None:
        """Hidden-test output of a swegemma verify result, with its verdict on the first line."""
        (self._dir(self.TEST_OUTPUTS) / f"{name}.txt").write_text(
            f"resolved={res.resolved} exit={res.test_exit_code} error={res.error_message}\n\n{res.test_output or ''}")
