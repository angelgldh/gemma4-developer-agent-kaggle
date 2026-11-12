"""Calibrate the local Docker sandbox: grading only, no model.

For every task, grade two patches with the harness's own `verify_task` in a fresh scorer-like container:
  - gold:  the reference fix (`patch`)          -> must RESOLVE
  - noop:  a patch that only adds a text file    -> must NOT resolve (tests run on the unfixed code)
A task is "calibrated" (usable for local scoring) when gold resolves and noop does not.

Results: data/local_eval/calibration/<name>/results.csv  (+ test_outputs/<id>.<gold|noop>.txt)
and a comparison with Zbigniew Kirchner's gold_patch_check.csv (his scorer-like sandbox: 127/129 gold pass).

Usage (harness venv):
    data/local_eval/venv/bin/python src/local_eval/calibrate.py --tasks rich_3905 requests_7433 --name smoke
    data/local_eval/venv/bin/python src/local_eval/calibrate.py --tasks all --name full
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import wheelsets  # noqa: E402
from run_local import DATA, REPO_ROOT, configure_docker, load_task_ids  # noqa: E402

NOOP_PATCH = """--- /dev/null
+++ b/zz_calibration_noop.txt
@@ -0,0 +1 @@
+no-op patch used by src/local_eval/calibrate.py
"""


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tasks", nargs="+", required=True, help="ids, files of ids, or 'all'")
    ap.add_argument("--name", required=True)
    ap.add_argument("--tasks-file", default=str(DATA / "tasks.jsonl"))
    ap.add_argument("--snapshots-dir", default=str(DATA / "snapshots"))
    ap.add_argument("--image", default="swebench-sandbox:latest")
    ap.add_argument("--skip-noop", action="store_true", help="only grade the reference patch")
    args = ap.parse_args()

    configure_docker()
    import sandbox_patches
    sandbox_patches.apply()
    from adk_submission import ModelRegistry
    from swegemma.config import EvalConfig
    from swegemma.evaluate import Evaluator
    from swegemma.harness.verification import verify_task
    from swegemma.models import load_tasks

    out = DATA / "local_eval" / "calibration" / args.name
    (out / "test_outputs").mkdir(parents=True, exist_ok=True)
    all_tasks = load_tasks(Path(args.tasks_file))
    ids = [t.instance_id for t in all_tasks] if args.tasks == ["all"] else load_task_ids(args.tasks)
    tasks = [t for t in all_tasks if t.instance_id in set(ids)]
    tasks.sort(key=lambda t: ids.index(t.instance_id))

    config = EvalConfig(
        tasks_path=Path(args.tasks_file), snapshots_dir=Path(args.snapshots_dir), results_dir=out / "results",
        submission_dir=REPO_ROOT / "submission", models=ModelRegistry(), sandbox="docker", image=args.image,
        verification_timeout_seconds=300, timeout_seconds=300,
    )
    evaluator = Evaluator(config)
    sandbox_patches.use_offline_network(evaluator)

    zk = {}
    zk_csv = DATA / "local_eval" / "zk_wheels" / "gold_patch_check.csv"
    if zk_csv.exists():
        zk = {r["instance_id"]: r for r in csv.DictReader(open(zk_csv))}

    fields = ["instance_id", "repo", "gold_resolved", "gold_exit", "noop_resolved", "noop_exit", "calibrated",
              "zk_gold_scorer_like", "agrees_with_zk", "seconds", "note"]
    rows = []
    for i, task in enumerate(tasks, 1):
        row = {"instance_id": task.instance_id, "repo": task.repo}
        t0 = time.time()
        snapshot = Path(args.snapshots_dir) / f"{task.instance_id}.tgz"
        try:
            config.wheels_dir = wheelsets.build(task.instance_id, task.repo, snapshot)
            for kind, patch in (("gold", task.patch.rstrip("\n") + "\n"), ("noop", NOOP_PATCH)):
                if kind == "noop" and args.skip_noop:
                    continue
                res = asyncio.run(verify_task(evaluator.docker, config, task, snapshot, agent_patch=patch))
                row[f"{kind}_resolved"] = bool(res.resolved)
                row[f"{kind}_exit"] = res.test_exit_code
                (out / "test_outputs" / f"{task.instance_id}.{kind}.txt").write_text(
                    f"resolved={res.resolved} exit={res.test_exit_code} error={res.error_message}\n\n{res.test_output or ''}")
        except Exception as exc:
            row["note"] = f"{type(exc).__name__}: {str(exc)[:200]}"
        row["calibrated"] = row.get("gold_resolved") is True and row.get("noop_resolved") in (False, None) and not args.skip_noop \
            if not args.skip_noop else row.get("gold_resolved") is True
        z = zk.get(task.instance_id, {})
        row["zk_gold_scorer_like"] = z.get("gold_passes_scorer_like")
        row["agrees_with_zk"] = (str(row.get("gold_resolved")) == z.get("gold_passes_scorer_like")) if z else None
        row["seconds"] = round(time.time() - t0)
        rows.append(row)
        print(f"[{i}/{len(tasks)}] {task.instance_id:<16} gold={row.get('gold_resolved')}({row.get('gold_exit')}) "
              f"noop={row.get('noop_resolved')}({row.get('noop_exit')}) zk={row['zk_gold_scorer_like']} "
              f"{row['seconds']}s {row.get('note') or ''}", flush=True)
        with open(out / "results.csv", "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=fields)
            w.writeheader()
            w.writerows(rows)

    n = len(rows)
    print(f"\ngold resolved: {sum(r.get('gold_resolved') is True for r in rows)}/{n} | "
          f"noop resolved (should be 0): {sum(r.get('noop_resolved') is True for r in rows)} | "
          f"calibrated: {sum(bool(r['calibrated']) for r in rows)}/{n} | "
          f"agrees with zk: {sum(r['agrees_with_zk'] is True for r in rows)}/{sum(r['agrees_with_zk'] is not None for r in rows)}")
    print(f"results: {out / 'results.csv'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
