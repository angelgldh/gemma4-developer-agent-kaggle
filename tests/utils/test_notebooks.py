"""Spec for the two Kaggle evaluation notebooks (private `debug_run`, public-ready `eval_bench`).

The two notebooks repeat most of their code on purpose (one local notebook per Kaggle notebook). These tests keep the
copies from drifting: every code cell starts with a `# == <name> ==` marker, all cells except `settings` must be
identical, and the task lists must match the repo's task-set files. Static checks only (no swegemma, no GPU).
"""

from __future__ import annotations

import ast
import json
from pathlib import Path

import pytest

from common.constants import (
    EXPERIMENTS_DATASET_SLUG,
    KAGGLE_OWNER,
    OOD45_KAGGLE_DATASET,
    OOD45_KAGGLE_SKIP,
    PRIVATE_BENCH_NOTEBOOK,
    PUBLIC_BENCH_NOTEBOOK,
    REPO_ROOT,
    SUBMISSION_DATASET_SLUG,
)
from common.repo_utils import read_id_file

CELL_ORDER = ["install", "settings", "task_sets", "setup", "vllm", "run", "leak_audit", "summary"]
SHARED_CELLS = [c for c in CELL_ORDER if c != "settings"]
SETTINGS_NAMES = {"SUBMISSION_DATASET", "TASK_SET", "OOD_SUBSET", "OOD_STATEMENT", "MAX_TASKS", "DRY_RUN"}
TASK_SETS_DIR = REPO_ROOT / "experiments" / "task_sets"
OOD45_CALIBRATED_IDS = REPO_ROOT / "data" / "local_eval" / "logs" / "ood45_calibrated.txt"
COMMON_SOURCES = {"wheelhouse": "metric/gemma-4-developer-agent-wheelhouse", "ood45": OOD45_KAGGLE_DATASET}
MODEL_31B = "google/gemma-4/Other/gemma-4-31b-it-qat-w4a16-ct/2"


def code_cells(path: Path) -> dict[str, str]:
    """Marker name -> source of each code cell (sources may be stored as a string or a list of lines)."""
    nb = json.loads(path.read_text())
    out: dict[str, str] = {}
    for cell in nb["cells"]:
        if cell["cell_type"] != "code":
            continue
        src = cell["source"] if isinstance(cell["source"], str) else "".join(cell["source"])
        first = src.splitlines()[0] if src else ""
        assert first.startswith("# == ") and first.endswith(" =="), f"{path.name}: code cell without marker: {first!r}"
        out[first[5:-3]] = src
    return out


def settings_values(path: Path) -> dict:
    """Literal values assigned in the settings cell."""
    tree = ast.parse(code_cells(path)["settings"])
    return {t.id: ast.literal_eval(node.value) for node in tree.body if isinstance(node, ast.Assign)
            for t in node.targets if isinstance(t, ast.Name)}


def task_list(path: Path, name: str) -> list[str]:
    tree = ast.parse(code_cells(path)["task_sets"])
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in node.targets):
            return list(ast.literal_eval(node.value))
    raise AssertionError(f"{name} not defined in {path.name}")


def metadata(path: Path) -> dict:
    return json.loads((path.parent / "kernel-metadata.json").read_text())


NOTEBOOKS = [PRIVATE_BENCH_NOTEBOOK, PUBLIC_BENCH_NOTEBOOK]


@pytest.mark.parametrize("path", NOTEBOOKS, ids=lambda p: p.stem)
def test_cells_in_order_and_compile(path):
    cells = code_cells(path)
    assert list(cells) == CELL_ORDER
    for name, src in cells.items():
        body = "\n".join("" if line.lstrip().startswith(("!", "%")) else line for line in src.splitlines())
        compile(body, f"{path.name}:{name}", "exec")


@pytest.mark.parametrize("path", NOTEBOOKS, ids=lambda p: p.stem)
def test_settings_cell_defines_the_knobs(path):
    values = settings_values(path)
    assert SETTINGS_NAMES <= set(values)
    assert values["DRY_RUN"] is False
    assert values["OOD_STATEMENT"] == "g1"          # the rewritten statement, never the original PR text


def test_shared_cells_are_identical():
    private, public = code_cells(PRIVATE_BENCH_NOTEBOOK), code_cells(PUBLIC_BENCH_NOTEBOOK)
    for name in SHARED_CELLS:
        assert private[name] == public[name], f"cell {name!r} differs between the two notebooks"


@pytest.mark.parametrize("name,file", [("DEV12", "dev12.txt"), ("DEV24", "dev24.txt")])
def test_dev_lists_match_task_set_files(name, file):
    assert task_list(PRIVATE_BENCH_NOTEBOOK, name) == read_id_file(TASK_SETS_DIR / file)


@pytest.mark.skipif(not OOD45_CALIBRATED_IDS.exists(), reason="needs the local OOD-45 calibration (data/)")
def test_ood_calibrated_list_matches_local_calibration():
    expected = [i for i in read_id_file(OOD45_CALIBRATED_IDS) if i not in OOD45_KAGGLE_SKIP]
    assert task_list(PRIVATE_BENCH_NOTEBOOK, "OOD45_CALIBRATED") == expected


def test_ood_skip_list_matches_constants():
    assert tuple(task_list(PRIVATE_BENCH_NOTEBOOK, "OOD45_SKIP")) == OOD45_KAGGLE_SKIP


def test_private_defaults_point_at_experiments():
    values = settings_values(PRIVATE_BENCH_NOTEBOOK)
    assert values["SUBMISSION_DATASET"] == f"{KAGGLE_OWNER}/{EXPERIMENTS_DATASET_SLUG}"
    assert values["OOD_SUBSET"] == "calibrated"
    sources = metadata(PRIVATE_BENCH_NOTEBOOK)["dataset_sources"]
    assert f"{KAGGLE_OWNER}/{EXPERIMENTS_DATASET_SLUG}" in sources
    assert f"{KAGGLE_OWNER}/{SUBMISSION_DATASET_SLUG}" not in sources     # never run the submit dataset by accident


def test_public_notebook_has_nothing_private():
    values = settings_values(PUBLIC_BENCH_NOTEBOOK)
    assert values["SUBMISSION_DATASET"] is None                  # None = the competition's sample_submission
    assert values["OOD_SUBSET"] == "all"
    text = PUBLIC_BENCH_NOTEBOOK.read_text()
    for private in (SUBMISSION_DATASET_SLUG, EXPERIMENTS_DATASET_SLUG):
        assert private not in text
    meta = metadata(PUBLIC_BENCH_NOTEBOOK)
    assert meta["is_private"] is True                            # published only after review
    assert not any(s.startswith(f"{KAGGLE_OWNER}/") for s in meta["dataset_sources"])


@pytest.mark.parametrize("path", NOTEBOOKS, ids=lambda p: p.stem)
def test_kernel_metadata_sources(path):
    meta = metadata(path)
    assert meta["competition_sources"] == ["gemma-4-developer-agent"]
    assert set(COMMON_SOURCES.values()) <= set(meta["dataset_sources"])
    assert meta["model_sources"] == [MODEL_31B]
    assert meta["enable_internet"] is False
    assert meta["code_file"] == path.name
