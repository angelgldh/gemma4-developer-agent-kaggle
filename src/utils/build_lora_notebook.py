"""Build the LoRA training notebook (kaggle_notebooks/lora_train): smoke or full mode, v10 embedded.

The install and vllm cells are copied from kaggle_notebooks/debug_run (proven code); the LoRA cells come from
utils/lora_cells.py. Inputs on Kaggle: the competition wheelhouse, the 31B model, and our private data dataset
(`upload_dataset.py --dataset lora`: sft.jsonl, tools.json, peft/accelerate wheels).

Pushing it starts a GPU session (costs quota): ask first, then `kaggle kernels push -p kaggle_notebooks/lora_train`.

Usage (.venv):
    python src/utils/build_lora_notebook.py --mode smoke
    python src/utils/build_lora_notebook.py --mode full
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from common.constants import PRIVATE_BENCH_NOTEBOOK
from common.repo_utils import git
from utils import constants as C
from utils import lora_cells as cells
from utils.build_ladder import debug_run_cells
from utils.package import BundleValidator


def build(mode: str) -> tuple[dict, dict]:
    commit = git("rev-parse", "--short", "HEAD") or "nogit"
    bundle = C.LORA_TARGET_BUNDLE
    v10 = {f.relative_to(bundle).as_posix(): f.read_text() for f in BundleValidator(bundle).validate().files
           if f.name != C.LADDER_SKIP_FILE}
    reused = debug_run_cells()
    sources = {
        "install": reused["install"],
        "settings": cells.SETTINGS.format(mode=mode, data_dataset=C.LORA_DATA_DATASET, train=C.LORA_TRAIN[mode]),
        "peft": cells.PEFT, "template_check": cells.TEMPLATE_CHECK,
        "script": f"# == script ==\nTRAIN_SCRIPT = {cells.TRAIN_SCRIPT!r}\n",
        "train": cells.TRAIN, "bundle": cells.BUNDLE.format(v10_files=v10), "vllm": reused["vllm"],
        "compare": cells.COMPARE, "save": cells.SAVE,
    }
    md = {"cell_type": "markdown", "id": "intro", "metadata": {},
          "source": cells.INTRO.format(mode=mode, data_dataset=C.LORA_DATA_DATASET, commit=commit)}
    code = [{"cell_type": "code", "id": n.replace("_", "-"), "metadata": {}, "execution_count": None, "outputs": [],
             "source": sources[n]} for n in C.LORA_CELL_ORDER]
    template = json.loads(PRIVATE_BENCH_NOTEBOOK.read_text())
    notebook = {"cells": [md, *code], "metadata": template.get("metadata", {}),
                "nbformat": template.get("nbformat", 4), "nbformat_minor": template.get("nbformat_minor", 5)}
    debug_meta = json.loads((PRIVATE_BENCH_NOTEBOOK.parent / "kernel-metadata.json").read_text())
    meta = {
        "id": C.LORA_KERNEL_ID, "title": C.LORA_KERNEL_ID.split("/")[1], "code_file": C.LORA_NOTEBOOK_FILE,
        "language": "python", "kernel_type": "notebook", "is_private": True, "enable_gpu": True,
        "enable_tpu": False, "enable_internet": False, "machine_shape": debug_meta.get("machine_shape", "NvidiaL4"),
        "docker_image": debug_meta["docker_image"], "competition_sources": debug_meta["competition_sources"],
        "dataset_sources": sorted(C.LADDER_DATASET_SOURCES | {C.LORA_DATA_DATASET}),
        "model_sources": debug_meta["model_sources"], "kernel_sources": [],
    }
    return notebook, meta


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mode", choices=sorted(C.LORA_TRAIN), required=True)
    ap.add_argument("--out", default=str(C.LORA_NOTEBOOK_DIR))
    args = ap.parse_args()
    notebook, meta = build(args.mode)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / C.LORA_NOTEBOOK_FILE).write_text(json.dumps(notebook, indent=1, ensure_ascii=False) + "\n")
    (out / "kernel-metadata.json").write_text(json.dumps(meta, indent=2) + "\n")
    print(f"wrote {out / C.LORA_NOTEBOOK_FILE} (mode {args.mode})")
    print(f"push (GPU, costs quota; ask first): kaggle kernels push -p {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
