"""OOD-45: the held-out task source (rodrigospalma/ood45-bugfix-split, CC BY 4.0; 45 post-release tasks, 17 repos).

Never tune prompts on it: evaluation only (make_task_set.py refuses it). The dataset is already in the swegemma format
and gated with the harness's verify_task in the sandbox image; this adapter only:
  1. downloads what the Docker sandbox needs: tasks.jsonl, the 45 snapshots, the x86_64-cp313 wheel manifest and the
     wheels it lists (each repo's environment incl. its env_overlay wheels `ood_*`), into data/ood45/ (gitignored);
  2. converts tasks.jsonl to swegemma fields with the REWRITTEN user-style statement (`problem_statement`; the
     original PR text carries parts of the fix and is dropped), and keeps the per-task flags (env_overlay,
     interface_hint, spec_added, ...) in task_flags.json for reporting cuts;
  3. defines the OOD45 TaskSource: each repo's wheel set is the dataset's manifest, used as is.

Usage (harness venv):
    data/local_eval/venv/bin/python -m local_eval.sources.ood45 download
    data/local_eval/venv/bin/python -m local_eval.sources.ood45 convert
    data/local_eval/venv/bin/python src/local_eval/calibrate.py --source ood45 --tasks all --name ood45_v1
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from local_eval import constants as C
from local_eval.task_source import TaskSource, WheelPolicy

SWEGEMMA_FIELDS = frozenset({"instance_id", "repo", "base_commit", "problem_statement", "patch", "test_patch",
                             "hints_text", "created_at", "FAIL_TO_PASS", "PASS_TO_PASS", "environment_setup_commit"})
FLAG_FIELDS = ("env_overlay", "interface_hint", "spec_added", "private_api_f2p", "test_coupled", "license",
               "problem_statement_source", "merged_at")
DOWNLOAD_WORKERS = 2
RATE_LIMIT_RETRIES = 8
RATE_LIMIT_WAIT_SECONDS = 30          # x attempt number (Kaggle answers HTTP 429 after ~100 quick requests)


def manifest_key(repo: str) -> str:
    """The dataset's wheel manifests are keyed by the repository name without its owner."""
    return repo.split("/", 1)[1]


def raw_tasks_file() -> Path:
    return C.OOD45_RAW_DIR / "tasks.jsonl"


def manifest_file() -> Path:
    return C.OOD45_RAW_DIR / "wheels" / C.OOD45_WHEEL_SET / "manifest.json"


def load_fixed_sets() -> dict[str, tuple[str, ...]]:
    """repo -> wheel names from the dataset manifest ({} until downloaded)."""
    if not manifest_file().exists() or not raw_tasks_file().exists():
        return {}
    manifest = json.loads(manifest_file().read_text())
    repos = {json.loads(line)["repo"] for line in raw_tasks_file().read_text().splitlines() if line.strip()}
    return {repo: tuple(manifest[manifest_key(repo)]) for repo in repos if manifest_key(repo) in manifest}


def convert(raw: Path, out: Path, flags_out: Path) -> int:
    """swegemma-format tasks (rewritten statements only) + per-task flags. Returns the number of tasks."""
    rows = [json.loads(line) for line in raw.read_text().splitlines() if line.strip()]
    kept = [r for r in rows if not r.get("excluded")]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("".join(json.dumps({k: v for k, v in r.items() if k in SWEGEMMA_FIELDS}) + "\n" for r in kept))
    flags_out.write_text(json.dumps({r["instance_id"]: {k: r.get(k) for k in FLAG_FIELDS} for r in kept}, indent=2))
    return len(kept)


# ---- download ----------------------------------------------------------------------------------------------------
def _kaggle() -> str:
    local = Path(sys.executable).parent / "kaggle"
    from common.constants import REPO_ROOT
    for cand in (local, REPO_ROOT / ".venv" / "bin" / "kaggle"):
        if cand.exists():
            return str(cand)
    return "kaggle"


def _fetch(remote: str, root: Path) -> str:
    """Download one dataset file to root/<remote> (the CLI keeps the dataset path; unzips if served compressed)."""
    target = root / remote
    if target.exists():
        return f"have {remote}"
    for attempt in range(1, RATE_LIMIT_RETRIES + 1):
        r = subprocess.run([_kaggle(), "datasets", "download", C.OOD45_DATASET, "-f", remote, "-p", str(root), "-q"],
                           capture_output=True, text=True)
        if "429" not in r.stdout + r.stderr:
            break
        time.sleep(RATE_LIMIT_WAIT_SECONDS * attempt)
    zipped = target.with_name(target.name + ".zip")
    if zipped.exists():
        with zipfile.ZipFile(zipped) as z:
            z.extractall(target.parent)
        zipped.unlink()
    if not target.exists():
        raise RuntimeError(f"download failed for {remote}: {r.stdout[-300:]} {r.stderr[-300:]}")
    return f"got {remote}"


def download() -> None:
    for remote in ("tasks.jsonl", f"wheels/{C.OOD45_WHEEL_SET}/manifest.json"):
        print(_fetch(remote, C.OOD45_RAW_DIR), flush=True)
    ids = [json.loads(line)["instance_id"] for line in raw_tasks_file().read_text().splitlines() if line.strip()]
    wheels = sorted({w for names in json.loads(manifest_file().read_text()).values() for w in names})
    jobs = [(f"snapshots/{i}.tgz", C.OOD45_DIR) for i in ids]        # -> OOD45_SNAPSHOTS_DIR
    jobs += [(f"wheels/house/{w}", C.OOD45_DIR) for w in wheels]     # -> OOD45_WHEEL_HOUSE
    print(f"{len(ids)} snapshots + {len(wheels)} wheels", flush=True)
    with ThreadPoolExecutor(DOWNLOAD_WORKERS) as pool:
        for n, msg in enumerate(pool.map(lambda job: _fetch(*job), jobs), 1):
            if n % 25 == 0 or n == len(jobs):
                print(f"[{n}/{len(jobs)}] {msg}", flush=True)


OOD45 = TaskSource(
    name="ood45",
    tasks_file=C.OOD45_TASKS_FILE,
    snapshots_dir=C.OOD45_SNAPSHOTS_DIR,
    wheel_policy=WheelPolicy(fixed_sets=load_fixed_sets()),
    calibration=C.OOD45_CALIBRATION,
    held_out=True,
    primary_wheels_dir=C.OOD45_WHEEL_HOUSE,
    fallback_wheel_dirs=(),
)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("action", choices=["download", "convert"])
    args = ap.parse_args()
    if args.action == "download":
        download()
    else:
        n = convert(raw_tasks_file(), C.OOD45_TASKS_FILE, C.OOD45_FLAGS_FILE)
        print(f"converted {n} tasks -> {C.OOD45_TASKS_FILE} (+ flags {C.OOD45_FLAGS_FILE})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
