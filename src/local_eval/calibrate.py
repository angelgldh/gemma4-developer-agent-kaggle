"""Calibrate the local Docker sandbox: grading only, no model.

For every task, grade two patches with the harness's own `verify_task` in a fresh scorer-like container:
  - gold:  the reference fix (`patch`)          -> must RESOLVE
  - noop:  a patch that only adds a text file    -> must NOT resolve (tests run on the unfixed code)
A task is "calibrated" (usable for local scoring) when gold resolves and noop does not.

Results: data/local_eval/calibration/<name>/results.csv  (+ test_outputs/<id>.<gold|noop>.txt)
and, when the source has one (public: Zbigniew Kirchner's gold_patch_check.csv, 127/129 gold pass), a comparison
with an independent sandbox's reference-patch results.

Usage (harness venv):
    data/local_eval/venv/bin/python src/local_eval/calibrate.py --tasks rich_3905 requests_7433 --name smoke
    data/local_eval/venv/bin/python src/local_eval/calibrate.py --tasks all --name full
    data/local_eval/venv/bin/python src/local_eval/calibrate.py --source ood45 --tasks all --name ood45_v1
"""

from __future__ import annotations

import argparse
import sys
import time

from common.repo_utils import git_state, now
from local_eval import constants as C
from local_eval.run_recorder import RunRecorder
from local_eval.session import HarnessSession
from local_eval.task_source import SOURCES, get_source

NOOP_PATCH = f"""--- /dev/null
+++ b/{C.NOOP_FILENAME}
@@ -0,0 +1 @@
+no-op patch used by src/local_eval/calibrate.py
"""
FIELDS = ["instance_id", "repo", "gold_resolved", "gold_exit", "noop_resolved", "noop_exit", "calibrated",
          "ref_gold_resolved", "agrees_with_ref", "seconds", "note"]


def is_calibrated(row: dict, skip_noop: bool) -> bool:
    if skip_noop:
        return row.get("gold_resolved") is True
    return row.get("gold_resolved") is True and row.get("noop_resolved") in (False, None)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source", default="public", choices=sorted(SOURCES))
    ap.add_argument("--tasks", nargs="+", required=True, help="ids, files of ids, or 'all'")
    ap.add_argument("--name", required=True)
    ap.add_argument("--image", default=C.SANDBOX_IMAGE)
    ap.add_argument("--skip-noop", action="store_true", help="only grade the reference patch")
    args = ap.parse_args()

    source = get_source(args.source)
    tasks = source.load_tasks(args.tasks)        # validates ids before anything is created
    rec = RunRecorder.create(C.CALIBRATION_DIR / args.name, fields=FIELDS, summary_name=C.CALIBRATION_RESULTS)
    rec.write_info({"name": args.name, "source": source.name, "started": now(), **git_state(), "tasks": args.tasks})
    session = HarnessSession.for_grading(source, rec.run_dir / "results", image=args.image).start()
    reference = source.reference_gold()

    for i, task in enumerate(tasks, 1):
        row = {"instance_id": task.instance_id, "repo": task.repo}
        t0 = time.time()
        try:
            for kind, patch in (("gold", task.patch), ("noop", NOOP_PATCH)):
                if kind == "noop" and args.skip_noop:
                    continue
                res = session.grade(task, patch)
                row[f"{kind}_resolved"] = bool(res.resolved)
                row[f"{kind}_exit"] = res.test_exit_code
                rec.save_grade(f"{task.instance_id}.{kind}", res)
        except Exception as exc:
            row["note"] = f"{type(exc).__name__}: {str(exc)[:200]}"
        row["calibrated"] = is_calibrated(row, args.skip_noop)
        ref = reference.get(task.instance_id)
        row["ref_gold_resolved"] = ref
        row["agrees_with_ref"] = (row.get("gold_resolved") is True) == ref if ref is not None else None
        row["seconds"] = round(time.time() - t0)
        rec.add_row(row)
        print(f"[{i}/{len(tasks)}] {task.instance_id:<16} gold={row.get('gold_resolved')}({row.get('gold_exit')}) "
              f"noop={row.get('noop_resolved')}({row.get('noop_exit')}) ref={row['ref_gold_resolved']} "
              f"{row['seconds']}s {row.get('note') or ''}", flush=True)

    rows = rec.rows
    print(f"\ngold resolved: {sum(r.get('gold_resolved') is True for r in rows)}/{len(rows)} | "
          f"noop resolved (should be 0): {sum(r.get('noop_resolved') is True for r in rows)} | "
          f"calibrated: {sum(bool(r['calibrated']) for r in rows)}/{len(rows)} | "
          f"agrees with reference sandbox: {sum(r['agrees_with_ref'] is True for r in rows)}/"
          f"{sum(r['agrees_with_ref'] is not None for r in rows)}")
    print(f"results: {rec.summary_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
