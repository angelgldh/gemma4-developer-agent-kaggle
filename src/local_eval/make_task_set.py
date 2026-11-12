"""Build a task set (ids only) from CALIBRATED tasks, stratified by repo and difficulty, with a fixed seed.

Only tasks where the reference patch resolves and the no-op patch does not (calibrate.py) are eligible, so a failure in a
local run is about the agent, not the environment. Near-empty statements (< --min-chars) are left out by default, so a
failure is less likely to be an unguessable task. Difficulty buckets as in notebooks/01_eda.ipynb:
easy = 1 file and <= 10 changed lines, medium = <= 3 files and <= 60 lines, hard = the rest.

Usage:
    python src/local_eval/make_task_set.py --calibration full_v1 --n 12 --out experiments/task_sets/dev12.txt
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import re
from collections import defaultdict
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def bucket(patch: str) -> str:
    files = re.findall(r"^\+\+\+ b/(\S+)", patch, re.M)
    lines = sum(1 for l in patch.splitlines() if (l.startswith("+") and not l.startswith("+++")) or (l.startswith("-") and not l.startswith("---")))
    if len(files) == 1 and lines <= 10:
        return "easy"
    if len(files) <= 3 and lines <= 60:
        return "medium"
    return "hard"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--calibration", required=True, help="name of a calibrate.py run")
    ap.add_argument("--n", type=int, default=12)
    ap.add_argument("--out", required=True)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--min-chars", type=int, default=150)
    ap.add_argument("--exclude", nargs="*", default=[], help="ids to leave out (e.g. another set)")
    args = ap.parse_args()

    cal = list(csv.DictReader(open(REPO_ROOT / "data" / "local_eval" / "calibration" / args.calibration / "results.csv")))
    ok = {r["instance_id"] for r in cal if r["calibrated"] == "True"}
    tasks = {json.loads(l)["instance_id"]: json.loads(l) for l in open(REPO_ROOT / "data" / "tasks.jsonl")}
    pool = [t for tid, t in tasks.items() if tid in ok and tid not in set(args.exclude)
            and len(t["problem_statement"]) >= args.min_chars]
    strata: dict[tuple[str, str], list[str]] = defaultdict(list)
    for t in pool:
        strata[(t["repo"], bucket(t["patch"]))].append(t["instance_id"])
    rng = random.Random(args.seed)
    for ids in strata.values():
        ids.sort()
        rng.shuffle(ids)

    # round-robin over strata, largest repos first, so every repo and bucket is represented
    order = sorted(strata, key=lambda k: (-len(strata[k]), k))
    picked: list[str] = []
    while len(picked) < args.n and any(strata.values()):
        for k in order:
            if strata[k] and len(picked) < args.n:
                picked.append(strata[k].pop())

    out = REPO_ROOT / args.out
    out.parent.mkdir(parents=True, exist_ok=True)
    header = (f"# {out.stem}: {len(picked)} calibrated public tasks, stratified by repo x difficulty\n"
              f"# source: calibration '{args.calibration}', seed {args.seed}, min statement chars {args.min_chars}\n")
    lines = [f"{tid}  # {tasks[tid]['repo']} {bucket(tasks[tid]['patch'])}" for tid in picked]
    out.write_text(header + "\n".join(lines) + "\n")
    print(header + "\n".join(lines))
    print(f"\neligible: {len(pool)} of {len(ok)} calibrated tasks -> wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
