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
  Several `--src` (experiments only) put each bundle in its own folder named after it (v4c/, v5/, ...), for a probe
  session that runs parent and variant in one notebook (debug_run setting BUNDLES = ['v4c', 'v5']).

Dry run by default: prints what it would upload and the exact command. Add --yes to upload.

Usage:
    python src/utils/upload_dataset.py                    # dry run
    python src/utils/upload_dataset.py --yes              # upload (message defaults to tag + commit)
    python src/utils/upload_dataset.py --yes -m "v1 retry"
    python src/utils/upload_dataset.py --src experiments/variants/v3b --dataset experiments --yes
    python src/utils/upload_dataset.py --src experiments/variants/v4c experiments/variants/v5 --dataset experiments --yes
    python src/utils/upload_dataset.py --dataset lora --yes -m "sft v1"        # data/lora as is (LoRA training)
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
from utils.constants import (
    DATASET_FOLDER,
    DATASET_KINDS,
    DATASET_LICENSE,
    DATASET_SUBTITLE,
    DEFAULT_DATASET_KIND,
    LORA_DATA_DIR,
    RAW_DATASET_KINDS,
)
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


def bundle_folders(srcs: list[Path], kind: str) -> dict[Path, str]:
    """Bundle -> folder inside the dataset: one bundle sits at the root; several get one folder each (their name)."""
    if len(srcs) == 1:
        return {srcs[0]: ""}
    if kind != "experiments":
        raise ValueError("several bundles go only to the experiments dataset (the submit notebook reads one bundle)")
    names = [s.name for s in srcs]
    if len(set(names)) != len(names):
        raise ValueError(f"bundle folder names must be unique: {names}")
    return {s: s.name for s in srcs}


def dataset_exists(ref: str) -> bool:
    r = subprocess.run([kaggle_cli(), "datasets", "status", ref], capture_output=True, text=True)
    return r.returncode == 0 and "404" not in (r.stdout + r.stderr) and "not found" not in (r.stdout + r.stderr).lower()


def upload_raw(ref: str, kind: str, src: Path, message: str, yes: bool) -> int:
    """Upload a data folder as is (e.g. data/lora: training examples, tool schemas, extra wheels). Private."""
    if not src.is_dir() or not any(src.iterdir()):
        print(f"nothing to upload in {src}")
        return 1
    stage = Path(tempfile.mkdtemp(prefix="kaggle_ds_"))
    (stage / "dataset-metadata.json").write_text(json.dumps(dataset_metadata(kind), indent=2))
    shutil.copytree(src, stage / src.name)
    exists = dataset_exists(ref)
    cmd = ([kaggle_cli(), "datasets", "version", "-p", str(stage), "-m", message, "-r", "tar"] if exists
           else [kaggle_cli(), "datasets", "create", "-p", str(stage), "-r", "tar"])
    print(f"Dataset : {ref} ({'exists, new version' if exists else 'new, PRIVATE'})")
    for p in sorted(stage.rglob("*")):
        if p.is_file():
            print(f"    {p.relative_to(stage)}  {p.stat().st_size:,} bytes")
    print(f"Command : {' '.join(cmd)}")
    if not yes:
        print("\nDry run. Re-run with --yes to upload.")
        shutil.rmtree(stage)
        return 0
    r = subprocess.run(cmd)
    shutil.rmtree(stage)
    return r.returncode


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--src", nargs="+", default=[str(SUBMISSION_DIR)], help="bundle folder(s)")
    ap.add_argument("--dataset", choices=sorted(DATASET_KINDS), default=DEFAULT_DATASET_KIND,
                    help="submission = read by the submit notebook; experiments = variants for debug runs")
    ap.add_argument("-m", "--message", help="version note (default: '<tag> <commit>')")
    ap.add_argument("--yes", action="store_true", help="actually upload (default is a dry run)")
    ap.add_argument("--allow-dirty", action="store_true", help="upload even if --src has uncommitted changes")
    args = ap.parse_args()

    ref = dataset_ref(args.dataset)
    if args.dataset in RAW_DATASET_KINDS:
        return upload_raw(ref, args.dataset, LORA_DATA_DIR, args.message or "lora data", args.yes)
    try:
        folders = bundle_folders([Path(s).resolve() for s in args.src], args.dataset)
    except ValueError as exc:
        print(exc)
        return 1

    # 1. validate every bundle, 2. refuse uncommitted ones
    staged: dict[Path, list[Path]] = {}
    any_dirty = False
    for src in folders:
        result = BundleValidator(src).validate()
        report = result.report
        for w in report.warnings:
            print(f"WARN  {src.name}: {w}")
        if report.errors:
            for e in report.errors:
                print(f"ERROR {src.name}: {e}")
            print("Validation failed; nothing uploaded.")
            return 1
        rel = src.relative_to(REPO_ROOT).as_posix() if src.is_relative_to(REPO_ROOT) else None
        dirty = rel is not None and bool(git("status", "--porcelain", "--", rel))
        if dirty and not args.allow_dirty:
            print(f"{rel}/ has uncommitted changes. Commit (and tag) first, or pass --allow-dirty.")
            return 1
        any_dirty |= dirty
        staged[src] = result.files
    commit = git("rev-parse", "--short", "HEAD") or "nogit"
    tag = git("describe", "--tags", "--exact-match", "HEAD") or "untagged"
    names = "+".join(s.name for s in folders)
    message = args.message or f"{names} {tag} {commit}" + (" (dirty)" if any_dirty else "")

    # 3. stage (one bundle at the root, several in one folder each)
    stage = Path(tempfile.mkdtemp(prefix="kaggle_ds_"))
    (stage / "dataset-metadata.json").write_text(json.dumps(dataset_metadata(args.dataset), indent=2))
    for src, files in staged.items():
        for f in files:
            dest = stage / DATASET_FOLDER / folders[src] / f.relative_to(src)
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
