"""Upload submission/ to a PRIVATE Kaggle dataset.

The dataset contents are exactly the submission folder (agent.yaml at the dataset root, plus configs/,
prompts/, ...). Verified on the first upload (v1): Kaggle unpacks the uploaded `submission.tar` into the
dataset root, so there is no extra `submission/` level. On Kaggle the files live under the dataset's mount
(e.g. /kaggle/input/gemma4-coding-agent-dec2026/agent.yaml); notebooks should locate `agent.yaml` with a glob
rather than hard-code the mount path.

What it does:
1. Validates submission/ with package.py (same checks as before zipping).
2. Refuses to upload if submission/ has uncommitted changes, so every dataset version maps to a commit.
3. Stages a temporary folder:  dataset-metadata.json + submission/<validated files>
   (the metadata file never lands in submission/, so it is never zipped into submission.zip).
   The single submission/ folder is uploaded as one tar, which keeps configs/ and prompts/ paths intact.
4. Creates the dataset (private) the first time, or adds a new version afterwards, with --dir-mode tar
   (the CLI default "skip" would silently drop folders).

Two private datasets (`--dataset`):
- `submission` (default): what the submit notebook packages (it reads the LATEST version), so only promoted versions.
- `experiments`: variants for 31B debug runs (`kaggle_notebooks/debug_run`); never read by the submit notebook.

Dry run by default: prints what it would upload and the exact command. Add --yes to upload.

Usage:
    python src/utils/upload_dataset.py                    # dry run
    python src/utils/upload_dataset.py --yes              # upload (message defaults to tag + commit)
    python src/utils/upload_dataset.py --yes -m "v1 retry"
    python src/utils/upload_dataset.py --src experiments/variants/v3b --dataset experiments --yes
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from common.constants import KAGGLE_OWNER, REPO_ROOT, SUBMISSION_DIR
from common.repo_utils import git
from utils.constants import DATASET_FOLDER, DATASET_KINDS, DATASET_LICENSE, DATASET_SUBTITLE, DEFAULT_DATASET_KIND
from utils.package import BundleValidator


def kaggle_cli() -> str:
    local = Path(sys.executable).parent / "kaggle"
    return str(local) if local.exists() else (shutil.which("kaggle") or "kaggle")


def dataset_ref(kind: str = DEFAULT_DATASET_KIND) -> str:
    """owner/slug of the private dataset for this kind (KeyError for an unknown kind)."""
    return f"{KAGGLE_OWNER}/{DATASET_KINDS[kind][0]}"


def dataset_metadata(kind: str = DEFAULT_DATASET_KIND) -> dict:
    return {"title": DATASET_KINDS[kind][1], "id": dataset_ref(kind), "subtitle": DATASET_SUBTITLE,
            "licenses": [{"name": DATASET_LICENSE}]}


def dataset_exists(ref: str) -> bool:
    r = subprocess.run([kaggle_cli(), "datasets", "status", ref], capture_output=True, text=True)
    return r.returncode == 0 and "404" not in (r.stdout + r.stderr) and "not found" not in (r.stdout + r.stderr).lower()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--src", default=str(SUBMISSION_DIR))
    ap.add_argument("--dataset", choices=sorted(DATASET_KINDS), default=DEFAULT_DATASET_KIND,
                    help="submission = read by the submit notebook; experiments = variants for debug runs")
    ap.add_argument("-m", "--message", help="version note (default: '<tag> <commit>')")
    ap.add_argument("--yes", action="store_true", help="actually upload (default is a dry run)")
    ap.add_argument("--allow-dirty", action="store_true", help="upload even if --src has uncommitted changes")
    args = ap.parse_args()

    src = Path(args.src).resolve()
    ref = dataset_ref(args.dataset)

    # 1. validate
    result = BundleValidator(src).validate()
    report, files = result.report, result.files
    for w in report.warnings:
        print(f"WARN  {w}")
    if report.errors:
        for e in report.errors:
            print(f"ERROR {e}")
        print("Validation failed; nothing uploaded.")
        return 1

    # 2. git state
    rel = src.relative_to(REPO_ROOT).as_posix() if src.is_relative_to(REPO_ROOT) else None
    dirty = rel is not None and bool(git("status", "--porcelain", "--", rel))
    commit = git("rev-parse", "--short", "HEAD") or "nogit"
    tag = git("describe", "--tags", "--exact-match", "HEAD") or "untagged"
    if dirty and not args.allow_dirty:
        print(f"{rel}/ has uncommitted changes. Commit (and tag) first, or pass --allow-dirty.")
        return 1
    message = args.message or f"{src.name} {tag} {commit}" + (" (dirty)" if dirty else "")

    # 3. stage
    stage = Path(tempfile.mkdtemp(prefix="kaggle_ds_"))
    (stage / "dataset-metadata.json").write_text(json.dumps(dataset_metadata(args.dataset), indent=2))
    for f in files:
        dest = stage / DATASET_FOLDER / f.relative_to(src)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, dest)

    exists = dataset_exists(ref)
    if exists:
        cmd = [kaggle_cli(), "datasets", "version", "-p", str(stage), "-m", message, "-r", "tar"]
    else:
        cmd = [kaggle_cli(), "datasets", "create", "-p", str(stage), "-r", "tar"]  # no -u: private

    print(f"Dataset : {ref} ({'exists, new version' if exists else 'new, PRIVATE'})")
    print(f"Message : {message}")
    print(f"Staged  : {stage}")
    for p in sorted(stage.rglob("*")):
        if p.is_file():
            print(f"    {p.relative_to(stage)}")
    print(f"Command : {' '.join(cmd)}")

    if not args.yes:
        print("\nDry run. Re-run with --yes to upload.")
        shutil.rmtree(stage)
        return 0

    r = subprocess.run(cmd)
    shutil.rmtree(stage)
    if r.returncode != 0:
        print("Upload failed.")
        return r.returncode
    print(f"\nDone. Check contents with:  kaggle datasets files {ref}")
    print(f"(Processing can take a minute.) Page: https://www.kaggle.com/datasets/{ref}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
