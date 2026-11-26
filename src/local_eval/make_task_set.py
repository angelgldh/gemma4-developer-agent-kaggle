"""Build a task set (ids only) from CALIBRATED tasks, stratified by repo and difficulty, with a fixed seed.

Only tasks where the reference patch resolves and the no-op patch does not (calibrate.py) are eligible, so a failure in a
local run is about the agent, not the environment. Near-empty statements (< --min-chars) are left out by default, so a
failure is less likely to be an unguessable task. Difficulty buckets as in notebooks/01_eda.ipynb:
easy = 1 file and <= 10 changed lines, medium = <= 3 files and <= 60 lines, hard = the rest.
`--include` keeps an existing set (e.g. dev12 inside dev24) so old runs stay comparable.
`--history <regraded summary.csv ...> --buckets sometimes:3,never_run:3,never_solved:2` draws per past-result bucket
(never_run / never_solved / sometimes / always, from re-graded runs), still stratified inside each bucket: a mix of
tasks that carry a solve signal and tasks never seen while designing (overfitting guard).
Held-out sources (OOD-45) are refused: they are for evaluation only, never for building tuning sets.

Usage (harness venv):
    data/local_eval/venv/bin/python src/local_eval/make_task_set.py --n 12 --out experiments/task_sets/dev12.txt
    data/local_eval/venv/bin/python src/local_eval/make_task_set.py --n 24 --include experiments/task_sets/dev12.txt \
        --out experiments/task_sets/dev24.txt
    data/local_eval/venv/bin/python src/local_eval/make_task_set.py --out experiments/task_sets/s3mix8.txt \
        --history data/runs/*/regraded/summary.csv data/runs/*/runs/*/regraded/summary.csv \
        --buckets sometimes:3,never_run:3,never_solved:2
"""

from __future__ import annotations

import argparse
import csv
import random
import sys
from collections import defaultdict
from pathlib import Path

from common.constants import REPO_ROOT
from common.repo_utils import diff_files
from local_eval import constants as C
from local_eval.task_source import SOURCES, get_source


def difficulty(patch: str) -> str:
    files = diff_files(patch)
    lines = sum(1 for line in patch.splitlines()
                if (line.startswith("+") and not line.startswith("+++")) or (line.startswith("-") and not line.startswith("---")))
    if len(files) == 1 and lines <= C.EASY_MAX_LINES:
        return "easy"
    if len(files) <= C.MEDIUM_MAX_FILES and lines <= C.MEDIUM_MAX_LINES:
        return "medium"
    return "hard"


class History:
    """Past results per task from re-graded summary.csv files (column `resolved`)."""

    BUCKETS = ("never_run", "never_solved", "sometimes", "always")

    def __init__(self, summaries: list[Path]) -> None:
        self.results: dict[str, list[bool]] = defaultdict(list)
        for f in summaries:
            with open(f) as fh:
                for row in csv.DictReader(fh):
                    self.results[row["instance_id"]].append(row["resolved"] == "True")

    def bucket(self, tid: str) -> str:
        r = self.results.get(tid)
        if not r:
            return "never_run"
        return "always" if all(r) else "sometimes" if any(r) else "never_solved"


def parse_buckets(spec: str) -> dict[str, int]:
    out = {}
    for part in spec.split(","):
        name, _, n = part.partition(":")
        if name not in History.BUCKETS or not n.isdigit():
            raise ValueError(f"bad bucket {part!r}: use name:count with name in {History.BUCKETS}")
        out[name] = int(n)
    return out


class TaskSetBuilder:
    """Round-robin over (repo, difficulty) strata, largest first, so every repo and bucket is represented."""

    def __init__(self, tasks: dict[str, dict], calibrated: set[str], seed: int = C.TASK_SET_SEED,
                 min_chars: int = C.TASK_SET_MIN_CHARS, exclude: list[str] = (), include: list[str] = ()) -> None:
        self.tasks = tasks
        self.include = list(include)
        self.pool = [tid for tid, t in tasks.items() if tid in calibrated and tid not in set(exclude)
                     and len(t["problem_statement"]) >= min_chars]
        bad = sorted(set(self.include) - set(self.pool))
        if bad:
            raise ValueError(f"--include ids not eligible (uncalibrated, excluded or too short): {bad}")
        self.rng = random.Random(seed)

    def pick(self, n: int) -> list[str]:
        return list(self.include) + self._round_robin([t for t in self.pool if t not in self.include],
                                                       n - len(self.include))

    def pick_by_history(self, history: History, quota: dict[str, int]) -> list[str]:
        """`quota[bucket]` tasks from each past-result bucket, stratified inside the bucket, in quota order."""
        picked = []
        for name, n in quota.items():
            ids = [t for t in self.pool if history.bucket(t) == name]
            if len(ids) < n:
                raise ValueError(f"bucket {name!r} has {len(ids)} eligible tasks, {n} asked")
            picked += self._round_robin(ids, n)
        return picked

    def _round_robin(self, pool: list[str], n: int) -> list[str]:
        strata: dict[tuple[str, str], list[str]] = defaultdict(list)
        for tid in pool:
            strata[(self.tasks[tid]["repo"], difficulty(self.tasks[tid]["patch"]))].append(tid)
        for ids in strata.values():
            ids.sort()
            self.rng.shuffle(ids)
        order = sorted(strata, key=lambda k: (-len(strata[k]), k))
        picked: list[str] = []
        while len(picked) < n and any(strata.values()):
            for k in order:
                if strata[k] and len(picked) < n:
                    picked.append(strata[k].pop())
        return picked


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source", default="public", choices=sorted(SOURCES))
    ap.add_argument("--calibration", help="calibrate.py run name (default: the source's)")
    ap.add_argument("--n", type=int, default=12)
    ap.add_argument("--out", required=True)
    ap.add_argument("--seed", type=int, default=C.TASK_SET_SEED)
    ap.add_argument("--min-chars", type=int, default=C.TASK_SET_MIN_CHARS)
    ap.add_argument("--exclude", nargs="*", default=[], help="ids to leave out (e.g. another set)")
    ap.add_argument("--include", help="id file whose tasks are kept (listed first)")
    ap.add_argument("--history", nargs="*", default=[], help="re-graded summary.csv files of past runs")
    ap.add_argument("--buckets", help="with --history: e.g. sometimes:3,never_run:3,never_solved:2")
    args = ap.parse_args()

    source = get_source(args.source)
    if source.held_out:
        print(f"source {source.name!r} is held out: evaluate on it, never build tuning sets from it")
        return 2
    calibration = args.calibration or source.calibration
    calibrated = source.calibrated_ids(calibration)
    tasks = source.raw_tasks()
    include = source.resolve_ids([args.include]) if args.include else []
    builder = TaskSetBuilder(tasks, calibrated, args.seed, args.min_chars, args.exclude, include)
    history = History([Path(f) for f in args.history]) if args.buckets else None
    picked = builder.pick_by_history(history, parse_buckets(args.buckets)) if history else builder.pick(args.n)

    out = REPO_ROOT / args.out
    out.parent.mkdir(parents=True, exist_ok=True)
    header = (f"# {out.stem}: {len(picked)} calibrated {source.name} tasks, stratified by repo x difficulty\n"
              f"# source: calibration '{calibration}', seed {args.seed}, min statement chars {args.min_chars}"
              + (f", includes {Path(args.include).name}" if include else "")
              + (f", buckets {args.buckets} from {len(args.history)} re-graded runs" if history else "") + "\n")
    lines = [f"{tid}  # {tasks[tid]['repo']} {difficulty(tasks[tid]['patch'])}"
             + (f" {history.bucket(tid)}" if history else "") for tid in picked]
    out.write_text(header + "\n".join(lines) + "\n")
    print(header + "\n".join(lines))
    print(f"\neligible: {len(builder.pool)} of {len(calibrated)} calibrated tasks -> wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
