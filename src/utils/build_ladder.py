"""Build the standalone v8 ladder notebook for one session: bundles embedded, no dataset needed.

Each `--bundles name:tasks` pair is a variant folder under experiments/variants/ and the tasks it runs (a task-set
file name under experiments/task_sets/ without .txt, or comma-separated ids). Every bundle is validated
(BundleValidator) and must be committed; its files and sha256 hashes are embedded in the notebook together with the
git commit. The install, vllm and harness cells are copied from kaggle_notebooks/debug_run (the proven code); the
ladder cells come from utils/ladder_cells.py. Output: kaggle_notebooks/ladder/{ladder.ipynb, kernel-metadata.json}.

Pushing it starts a GPU session (costs quota): ask first, then `kaggle kernels push -p kaggle_notebooks/ladder`.

Usage (.venv):
    python src/utils/build_ladder.py --session s1 --bundles v8:probe8 v8r1:probe8 v8r1wf:wf4 v8r2:probe8
    python src/utils/build_ladder.py --session smoke --bundles v8:rich_3905 --allow-dirty
    python src/utils/build_ladder.py --session teacher --bundles v10t:lora_teacher40 --hint-bundles v10t
    python src/utils/build_ladder.py --session loraeval --bundles v8r5c:lora_heldout10 v10lora:lora_heldout10 \\
        --adapter-bundles v10lora --adapter-kernel angelgldh/gemma4-lora-train
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from common.constants import PRIVATE_BENCH_NOTEBOOK, PUBLIC_TASKS_FILE, REPO_ROOT
from common.repo_utils import git, read_id_file
from utils import constants as C
from utils import ladder_cells as cells
from utils.package import BundleValidator
from utils.teacher_hints import HintBuilder

VARIANTS = REPO_ROOT / "experiments" / "variants"
TASK_SETS = REPO_ROOT / "experiments" / "task_sets"


def resolve_tasks(spec: str) -> list[str]:
    """A task-set name (experiments/task_sets/<name>.txt) or comma-separated ids."""
    f = TASK_SETS / f"{spec}.txt"
    return read_id_file(f) if f.exists() else [t.strip() for t in spec.split(",") if t.strip()]


def bundle_entry(name: str, tasks: list[str], allow_dirty: bool = False) -> dict:
    src = VARIANTS / name
    if not (src / "agent.yaml").exists():
        raise ValueError(f"no bundle at {src}")
    result = BundleValidator(src).validate()
    if result.report.errors:
        raise ValueError(f"{name}: invalid bundle: {result.report.errors}")
    rel = src.relative_to(REPO_ROOT).as_posix()
    if not allow_dirty and git("status", "--porcelain", "--", rel):
        raise ValueError(f"{name}: {rel}/ has uncommitted changes (commit first, or --allow-dirty)")
    files = {f.relative_to(src).as_posix(): f.read_text() for f in result.files if f.name != C.LADDER_SKIP_FILE}
    return {"files": files, "tasks": tasks,
            "sha256": {r: hashlib.sha256(t.encode()).hexdigest()[:12] for r, t in files.items()}}


def debug_run_cells() -> dict[str, str]:
    nb = json.loads(PRIVATE_BENCH_NOTEBOOK.read_text())
    out = {}
    for c in nb["cells"]:
        if c["cell_type"] == "code":
            src = c["source"] if isinstance(c["source"], str) else "".join(c["source"])
            out[src.splitlines()[0][5:-3]] = src
    return out


def build(session: str, pairs: list[tuple[str, list[str]]], allow_dirty: bool = False,
          hints: dict[str, dict[str, str]] | None = None, adapters: dict[str, str] | None = None,
          adapter_kernel: str | None = None) -> tuple[dict, dict]:
    """(notebook json, kernel metadata) for one ladder session. `hints`: bundle -> task -> privileged hint text
    (teacher runs only; the run cell sets it as the task's hints_text). `adapters`: bundle -> adapter name; the
    setup cell copies the adapter from `adapter_kernel`'s output (the LoRA training notebook) into the bundle and
    adds `adapter: <name>` to its agent.yaml (adapters are never embedded or committed)."""
    if adapters and not adapter_kernel:
        raise ValueError("adapter bundles need adapter_kernel (the training notebook whose output holds the adapter)")
    commit = git("rev-parse", "--short", "HEAD") or "nogit"
    ladder = {"session": session, "commit": commit,
              "bundles": {name: bundle_entry(name, tasks, allow_dirty) for name, tasks in pairs}}
    for name, adapter in (adapters or {}).items():
        ladder["bundles"][name]["adapter"] = adapter
    if adapter_kernel:
        ladder["adapter_kernel"] = adapter_kernel
    for name, per_task in (hints or {}).items():
        missing = [t for t in ladder["bundles"][name]["tasks"] if t not in per_task]
        if missing:
            raise ValueError(f"{name}: no hint for {missing}")
        ladder["bundles"][name]["hints"] = {t: per_task[t] for t in ladder["bundles"][name]["tasks"]}
    reused = debug_run_cells()
    md = lambda i, s: {"cell_type": "markdown", "id": i, "metadata": {}, "source": s}  # noqa: E731
    code = lambda i, s: {"cell_type": "code", "id": i, "metadata": {}, "execution_count": None,  # noqa: E731
                         "outputs": [], "source": s}
    rungs = ", ".join(f"`{n}` ({len(t)} tasks)" for n, t in pairs)
    every = C.LADDER_SNAPSHOT_EVERY_SECONDS
    sources = {
        "install": reused["install"],
        "settings": cells.SETTINGS.format(session=session, every=every),
        "bundles": cells.BUNDLES.format(commit=commit, ladder=repr(ladder)),
        "setup": cells.SETUP, "vllm": reused["vllm"], "harness": reused["harness"],
        "watcher": cells.WATCHER, "run": cells.RUN, "leak_audit": cells.LEAK_AUDIT, "summary": cells.SUMMARY,
    }
    nb_cells = [md("intro", cells.INTRO.format(session=session, commit=commit, rungs=rungs, every=every))]
    nb_cells += [code(name.replace("_", "-"), sources[name]) for name in C.LADDER_CELL_ORDER]
    template = json.loads(PRIVATE_BENCH_NOTEBOOK.read_text())
    notebook = {"cells": nb_cells, "metadata": template.get("metadata", {}), "nbformat": template.get("nbformat", 4),
                "nbformat_minor": template.get("nbformat_minor", 5)}
    debug_meta = json.loads((PRIVATE_BENCH_NOTEBOOK.parent / "kernel-metadata.json").read_text())
    meta = {
        "id": C.LADDER_KERNEL_ID, "title": C.LADDER_KERNEL_ID.split("/")[1], "code_file": C.LADDER_NOTEBOOK_FILE,
        "language": "python", "kernel_type": "notebook", "is_private": True, "enable_gpu": True,
        "enable_tpu": False, "enable_internet": False, "machine_shape": debug_meta.get("machine_shape", "NvidiaL4"),
        "docker_image": debug_meta["docker_image"], "competition_sources": debug_meta["competition_sources"],
        "dataset_sources": [s for s in debug_meta["dataset_sources"] if s in C.LADDER_DATASET_SOURCES],
        "model_sources": debug_meta["model_sources"], "kernel_sources": [adapter_kernel] if adapter_kernel else [],
    }
    return notebook, meta


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--session", required=True)
    ap.add_argument("--bundles", nargs="+", required=True, help="name:tasks, e.g. v8:probe8 v8r1wf:wf4")
    ap.add_argument("--out", default=str(C.LADDER_NOTEBOOK_DIR))
    ap.add_argument("--allow-dirty", action="store_true")
    ap.add_argument("--adapter-bundles", nargs="*", default=[], help="bundles that get the trained adapter (main_lora)")
    ap.add_argument("--adapter-kernel", help="training notebook whose output holds adapters/<name>/")
    ap.add_argument("--hint-bundles", nargs="*", default=[],
                    help="teacher bundles: each task gets the privileged hint (teacher_hints.py) as hints_text")
    args = ap.parse_args()
    try:
        pairs = [(b.split(":", 1)[0], resolve_tasks(b.split(":", 1)[1])) for b in args.bundles]
        hints = None
        if args.hint_bundles:
            tasks = {t["instance_id"]: t for t in map(json.loads, PUBLIC_TASKS_FILE.read_text().splitlines()) if t}
            builder = HintBuilder()
            hints = {n: {t: builder.hints_text(tasks[t]) for t in ids} for n, ids in pairs if n in args.hint_bundles}
        adapters = {n: C.LORA_ADAPTER_NAME for n in args.adapter_bundles}
        notebook, meta = build(args.session, pairs, args.allow_dirty, hints, adapters, args.adapter_kernel)
    except (ValueError, IndexError) as exc:
        print(exc)
        return 1
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / C.LADDER_NOTEBOOK_FILE).write_text(json.dumps(notebook, indent=1, ensure_ascii=False) + "\n")
    (out / "kernel-metadata.json").write_text(json.dumps(meta, indent=2) + "\n")
    for name, tasks in pairs:
        print(f"  {name:10} {len(tasks)} tasks: {', '.join(tasks)}")
    print(f"wrote {out / C.LADDER_NOTEBOOK_FILE} (session {args.session})")
    print(f"push (GPU, costs quota; ask first): kaggle kernels push -p {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
