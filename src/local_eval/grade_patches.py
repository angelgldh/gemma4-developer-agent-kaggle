"""Re-grade agent patches from another run (e.g. a Kaggle debug run) in the calibrated local Docker sandbox.

The Kaggle debug notebook's own grading is unreliable (missing test dependencies, installed package shadows the
workspace), so its patches are graded here with the same HarnessSession that calibrate.py validated. No model.

Input:  a run folder with patches/<id>.patch (local layout) or debug_out/patches/<id>.patch (Kaggle layout).
Output: <run>/regraded/summary.csv (same columns as a local run, so analyze_run.py --compare works on it)
        <run>/regraded/test_outputs/<id>.txt
Tool calls and duration are copied from the run's own summary.csv. Tasks that are not calibrated in the source's
calibration are graded but flagged, and should not be counted.

--at-minutes 4,6,8,10 (v8 ladder runs, which snapshot the patch every ~30 s under a 30-min ceiling): grades the patch
each task had at minute T into <run>/regraded_at_<T>/ (the final patch once the agent had finished), so
"solved vs time cap" comes out of one run. Identical patches are graded once.

Usage (harness venv):
    data/local_eval/venv/bin/python src/local_eval/grade_patches.py data/runs/v2_31b_dev12
    data/local_eval/venv/bin/python src/local_eval/grade_patches.py data/runs/v1_debug --tasks rich_3905
    python src/utils/analyze_run.py --compare data/local_eval/runs/v2_e4b_dev12_r1 data/runs/v2_31b_dev12/regraded
    data/local_eval/venv/bin/python src/local_eval/grade_patches.py data/runs/s1/runs/v8 --at-minutes 4,6,8,10
"""

from __future__ import annotations

import argparse
import csv
import sys
import time
from pathlib import Path

from common import constants as CC
from common.repo_utils import RunLayout, git_state, now
from local_eval import constants as C
from local_eval.run_recorder import RunRecorder
from local_eval.session import HarnessSession
from local_eval.task_source import SOURCES, get_source

FIELDS = ["instance_id", "repo", "resolved", "test_exit_code", "tool_calls", "duration_seconds", "patch_chars",
          "calibrated", "kaggle_resolved", "error"]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run", help="run folder (local or Kaggle debug layout)")
    ap.add_argument("--source", default="public", choices=sorted(SOURCES))
    ap.add_argument("--tasks", nargs="+", help="ids or files of ids (default: every task in the run)")
    ap.add_argument("--calibration", help="calibrate.py run used to flag uncalibrated tasks (default: the source's)")
    ap.add_argument("--image", default=C.SANDBOX_IMAGE)
    ap.add_argument("--at-minutes", help="comma-separated minutes: grade the snapshot patch at each T (ladder runs)")
    args = ap.parse_args()

    source = get_source(args.source)
    layout = RunLayout.of(Path(args.run))
    run, patches_dir, src_summary = layout.run, layout.patches_dir, layout.summary_csv
    orig = {r["instance_id"]: r for r in csv.DictReader(open(src_summary))} if src_summary.exists() else {}
    # tasks with no patch file (agent submitted nothing) still count as unresolved
    ids = args.tasks or sorted(set(orig) | {p.stem for p in patches_dir.glob("*.patch")})
    calibrated = source.calibrated_ids(args.calibration)

    tasks = {t.instance_id: t for t in source.load_tasks(ids)}
    if args.at_minutes:
        minutes = [float(m) for m in args.at_minutes.split(",")]
        graded: dict[tuple[str, str], object] = {}
        for m in minutes:
            label = f"{m:g}"
            print(f"\n== patch at minute {label}")
            grade_all(run / f"{CC.REGRADED_AT_PREFIX}{label}", tasks, orig, calibrated, source, args.image,
                      lambda tid, m=m: layout.patch_at(tid, m * 60, _duration(orig.get(tid, {}))), graded)
        return 0
    grade_all(run / C.REGRADED_SUBDIR, tasks, orig, calibrated, source, args.image,
              lambda tid: (patches_dir / f"{tid}.patch").read_text() if (patches_dir / f"{tid}.patch").exists() else "")
    return 0


def _duration(row: dict) -> float | None:
    try:
        return float(row.get("duration_seconds") or "")
    except ValueError:
        return None


def grade_all(out_dir: Path, tasks: dict, orig: dict, calibrated: set, source, image: str, patch_for, cache=None) -> None:
    """Grade patch_for(task_id) for every task into out_dir (summary.csv + test outputs); cache reuses grades of
    identical patches (snapshot mode)."""
    rec = RunRecorder.create(out_dir, fields=FIELDS, exist_ok=True)
    rec.write_info({"graded_dir": str(out_dir), "source": source.name, "started": now(), **git_state()})
    session = HarnessSession.for_grading(source, rec.run_dir / "results", image=image)
    cache = {} if cache is None else cache
    for i, tid in enumerate(tasks, 1):
        task, o, t0 = tasks[tid], orig.get(tid, {}), time.time()
        patch = patch_for(tid)
        row = {"instance_id": tid, "repo": task.repo, "tool_calls": o.get("tool_calls", ""),
               "duration_seconds": o.get("duration_seconds", ""), "patch_chars": len(patch),
               "calibrated": tid in calibrated, "kaggle_resolved": o.get("resolved", ""), "error": ""}
        if not patch.strip():
            row.update(resolved=False, test_exit_code="", error="empty patch")
        else:
            try:
                key = (tid, patch)
                res = cache.get(key) or session.grade(task, patch)
                cache[key] = res
                row.update(resolved=bool(res.resolved), test_exit_code=res.test_exit_code, error=res.error_message or "")
                rec.save_grade(tid, res)
            except Exception as exc:
                row.update(resolved="", test_exit_code="", error=f"{type(exc).__name__}: {str(exc)[:200]}")
        rec.add_row(row)
        print(f"[{i}/{len(tasks)}] {tid:<16} resolved={row['resolved']}({row['test_exit_code']}) "
              f"kaggle={row['kaggle_resolved'] or '-'} calibrated={row['calibrated']} {round(time.time() - t0)}s "
              f"{row['error'][:80]}", flush=True)

    rows = rec.rows
    ok = [r for r in rows if r["calibrated"]]
    differs = [r["instance_id"] for r in rows if r["kaggle_resolved"] and str(r["resolved"]) != r["kaggle_resolved"]]
    print(f"\nresolved (calibrated tasks only): {sum(r['resolved'] is True for r in ok)}/{len(ok)} | "
          f"all: {sum(r['resolved'] is True for r in rows)}/{len(rows)} | differs from Kaggle's grade: {differs}")
    print(f"results: {rec.summary_path}")


if __name__ == "__main__":
    sys.exit(main())
