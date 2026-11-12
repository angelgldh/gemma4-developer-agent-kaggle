"""Re-grade agent patches from another run (e.g. a Kaggle debug run) in the calibrated local Docker sandbox.

The Kaggle debug notebook's own grading is unreliable (missing test dependencies, installed package shadows the
workspace), so its patches are graded here with the same `verify_task` + per-task wheels + harness fixes that
calibrate.py validated. No model is involved.

Input:  a run folder with patches/<id>.patch (local layout) or debug_out/patches/<id>.patch (Kaggle layout).
Output: <run>/regraded/summary.csv (same columns as a local run, so analyze_run.py --compare works on it)
        <run>/regraded/test_outputs/<id>.txt
Tool calls and duration are copied from the run's own summary.csv. Tasks that are not calibrated in --calibration
are graded but flagged, and should not be counted.

Usage (harness venv):
    data/local_eval/venv/bin/python src/local_eval/grade_patches.py data/runs/v2_31b_dev12
    data/local_eval/venv/bin/python src/local_eval/grade_patches.py data/runs/v1_debug --tasks rich_3905
    python src/utils/analyze_run.py --compare data/local_eval/runs/v2_e4b_dev12_r1 data/runs/v2_31b_dev12/regraded
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import wheelsets  # noqa: E402
from run_local import DATA, REPO_ROOT, configure_docker, load_task_ids  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run", help="run folder (local or Kaggle debug layout)")
    ap.add_argument("--tasks", nargs="+", help="ids or files of ids (default: every patch in the run)")
    ap.add_argument("--calibration", default="full_v1", help="calibrate.py run used to flag uncalibrated tasks")
    ap.add_argument("--tasks-file", default=str(DATA / "tasks.jsonl"))
    ap.add_argument("--snapshots-dir", default=str(DATA / "snapshots"))
    ap.add_argument("--image", default="swebench-sandbox:latest")
    args = ap.parse_args()

    run = Path(args.run).resolve()
    src = run / "debug_out" if (run / "debug_out" / "patches").exists() else run
    patches_dir, src_summary = src / "patches", src / "summary.csv"
    orig = {r["instance_id"]: r for r in csv.DictReader(open(src_summary))} if src_summary.exists() else {}
    # tasks with no patch file (agent submitted nothing) still count as unresolved
    ids = load_task_ids(args.tasks) if args.tasks else sorted(set(orig) | {p.stem for p in patches_dir.glob("*.patch")})

    cal_csv = DATA / "local_eval" / "calibration" / args.calibration / "results.csv"
    calibrated = {r["instance_id"] for r in csv.DictReader(open(cal_csv)) if r["calibrated"] == "True"}

    configure_docker()
    import sandbox_patches
    sandbox_patches.apply()
    from adk_submission import ModelRegistry
    from swegemma.config import EvalConfig
    from swegemma.evaluate import Evaluator
    from swegemma.harness.verification import verify_task
    from swegemma.models import load_tasks

    out = run / "regraded"
    (out / "test_outputs").mkdir(parents=True, exist_ok=True)
    tasks = {t.instance_id: t for t in load_tasks(Path(args.tasks_file))}
    config = EvalConfig(
        tasks_path=Path(args.tasks_file), snapshots_dir=Path(args.snapshots_dir), results_dir=out / "results",
        submission_dir=REPO_ROOT / "submission", models=ModelRegistry(), sandbox="docker", image=args.image,
        verification_timeout_seconds=300, timeout_seconds=300,
    )
    evaluator = Evaluator(config)
    sandbox_patches.use_offline_network(evaluator)

    fields = ["instance_id", "repo", "resolved", "test_exit_code", "tool_calls", "duration_seconds", "patch_chars",
              "calibrated", "kaggle_resolved", "error"]
    rows = []
    for i, tid in enumerate(ids, 1):
        task, o, t0 = tasks[tid], orig.get(tid, {}), time.time()
        pf = patches_dir / f"{tid}.patch"
        patch = pf.read_text() if pf.exists() else ""
        row = {"instance_id": tid, "repo": task.repo, "tool_calls": o.get("tool_calls", ""),
               "duration_seconds": o.get("duration_seconds", ""), "patch_chars": len(patch),
               "calibrated": tid in calibrated, "kaggle_resolved": o.get("resolved", ""), "error": ""}
        if not patch.strip():
            row.update(resolved=False, test_exit_code="", error="empty patch")
        else:
            snapshot = Path(args.snapshots_dir) / f"{tid}.tgz"
            try:
                config.wheels_dir = wheelsets.build(tid, task.repo, snapshot)
                res = asyncio.run(verify_task(evaluator.docker, config, task, snapshot,
                                              agent_patch=patch.rstrip("\n") + "\n"))
                row.update(resolved=bool(res.resolved), test_exit_code=res.test_exit_code, error=res.error_message or "")
                (out / "test_outputs" / f"{tid}.txt").write_text(
                    f"resolved={res.resolved} exit={res.test_exit_code} error={res.error_message}\n\n{res.test_output or ''}")
            except Exception as exc:
                row.update(resolved="", test_exit_code="", error=f"{type(exc).__name__}: {str(exc)[:200]}")
        rows.append(row)
        print(f"[{i}/{len(ids)}] {tid:<16} resolved={row['resolved']}({row['test_exit_code']}) "
              f"kaggle={row['kaggle_resolved'] or '-'} calibrated={row['calibrated']} {round(time.time() - t0)}s "
              f"{row['error'][:80]}", flush=True)
        with open(out / "summary.csv", "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=fields)
            w.writeheader()
            w.writerows(rows)

    ok = [r for r in rows if r["calibrated"]]
    print(f"\nresolved (calibrated tasks only): {sum(r['resolved'] is True for r in ok)}/{len(ok)} | "
          f"all: {sum(r['resolved'] is True for r in rows)}/{len(rows)} | "
          f"differs from Kaggle's grade: {[r['instance_id'] for r in rows if r['kaggle_resolved'] and str(r['resolved']) != r['kaggle_resolved']]}")
    print(f"results: {out / 'summary.csv'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
