"""Spec for the LoRA training notebook (build_lora_notebook.py + lora_cells.py)."""

from __future__ import annotations

import ast

import pytest

from utils import build_lora_notebook as B
from utils import constants as C
from utils.build_ladder import debug_run_cells


def cells_of(nb: dict) -> dict[str, str]:
    return {c["source"].splitlines()[0][5:-3]: c["source"] for c in nb["cells"] if c["cell_type"] == "code"}


@pytest.mark.parametrize("mode", ["smoke", "full"])
def test_cells_in_order_compile_and_reuse_the_proven_cells(mode: str) -> None:
    nb, meta = B.build(mode)
    cells = cells_of(nb)
    assert tuple(cells) == C.LORA_CELL_ORDER
    for name, src in cells.items():
        compile(src, name, "exec")
    for name in ("install", "vllm"):
        assert cells[name] == debug_run_cells()[name]
    settings = {n.targets[0].id: ast.literal_eval(n.value) for n in ast.parse(cells["settings"]).body
                if isinstance(n, ast.Assign)}
    assert settings["MODE"] == mode and settings["TRAIN"] == C.LORA_TRAIN[mode]
    assert meta["id"] == C.LORA_KERNEL_ID and meta["is_private"] and meta["enable_gpu"] and not meta["enable_internet"]
    assert C.LORA_DATA_DATASET in meta["dataset_sources"]


def test_train_script_compiles_and_bundle_is_v10() -> None:
    nb, _ = B.build("smoke")
    cells = cells_of(nb)
    script = ast.literal_eval(ast.parse(cells["script"]).body[0].value)
    compile(script, "train_lora.py", "exec")
    v10 = ast.literal_eval(next(n.value for n in ast.parse(cells["bundle"]).body
                                if isinstance(n, ast.Assign) and n.targets[0].id == "V10"))
    assert v10["agent.yaml"] == (C.LORA_TARGET_BUNDLE / "agent.yaml").read_text()
    assert "NOTES.md" not in v10
