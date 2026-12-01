"""Spec for the standalone ladder notebook (build_ladder.py + ladder_cells.py) and its patch-snapshot watcher.

Built from the repo's real variant folders (no competition data); the watcher runs on a fake sandbox folder with a
real git repo tagged _swegemma_baseline, like the harness's subprocess sandbox.
"""

from __future__ import annotations

import ast
import json
import subprocess
import time
from pathlib import Path

import pytest

from common.constants import EXPERIMENTS_DATASET_SLUG, PRIVATE_BENCH_NOTEBOOK, SUBMISSION_DATASET_SLUG
from utils import build_ladder as B
from utils import constants as C
from utils import ladder_cells

PAIRS = [("v8", ["rich_3905", "requests_7328"]), ("v8r1wf", ["fastapi_15280"])]


def cells_of(nb: dict) -> dict[str, str]:
    return {c["source"].splitlines()[0][5:-3]: c["source"] for c in nb["cells"] if c["cell_type"] == "code"}


@pytest.fixture(scope="module")
def built() -> tuple[dict, dict]:
    return B.build("t1", PAIRS, allow_dirty=True)


def test_cells_in_order_and_compile(built) -> None:
    nb, _ = built
    cells = cells_of(nb)
    assert tuple(cells) == C.LADDER_CELL_ORDER
    for name, src in cells.items():
        body = "\n".join("" if ln.lstrip().startswith(("!", "%")) else ln for ln in src.splitlines())
        compile(body, name, "exec")


def test_bundles_are_embedded_exactly(built) -> None:
    nb, _ = built
    tree = ast.parse(cells_of(nb)["bundles"])
    ladder = ast.literal_eval(next(n.value for n in tree.body if isinstance(n, ast.Assign)))
    assert list(ladder["bundles"]) == ["v8", "v8r1wf"] and ladder["session"] == "t1"
    for name, tasks in PAIRS:
        entry, src = ladder["bundles"][name], B.VARIANTS / name
        assert entry["tasks"] == tasks
        expected = {p.relative_to(src).as_posix() for p in src.rglob("*") if p.is_file() and p.name != "NOTES.md"}
        assert set(entry["files"]) == expected
        for rel, text in entry["files"].items():
            assert text == (src / rel).read_text()


def test_standalone_metadata_no_dataset_of_ours(built) -> None:
    nb, meta = built
    assert meta["id"] == C.LADDER_KERNEL_ID and meta["is_private"] and meta["enable_gpu"] and not meta["enable_internet"]
    assert meta["code_file"] == C.LADDER_NOTEBOOK_FILE
    assert meta["dataset_sources"] == ["metric/gemma-4-developer-agent-wheelhouse"]
    text = json.dumps(nb)
    assert EXPERIMENTS_DATASET_SLUG not in text and SUBMISSION_DATASET_SLUG not in text


def test_reused_cells_are_debug_runs(built) -> None:
    nb, _ = built
    mine, theirs = cells_of(nb), B.debug_run_cells()
    for name in ("install", "vllm", "harness"):
        assert mine[name] == theirs[name], name
    assert PRIVATE_BENCH_NOTEBOOK.exists()


def test_uncommitted_bundles_are_refused(monkeypatch) -> None:
    monkeypatch.setattr(B, "git", lambda *a: " M experiments/variants/v8/agent.yaml" if a[0] == "status" else "abc1234")
    with pytest.raises(ValueError, match="uncommitted"):
        B.build("t1", PAIRS)


def test_tasks_from_a_set_name_or_ids() -> None:
    assert B.resolve_tasks("probe8")[0] == "requests_7328" and len(B.resolve_tasks("probe8")) == 8
    assert B.resolve_tasks("rich_3905,requests_7328") == ["rich_3905", "requests_7328"]


# ---- the snapshot watcher ------------------------------------------------------------------------------------------
def git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=repo, check=True, capture_output=True)


def fake_sandbox(root: Path, name: str) -> Path:
    ws = root / f"swegemma_sandbox_{name}_x" / "workspace"
    ws.mkdir(parents=True)
    (ws / "a.py").write_text("x = 1\n")
    git(ws, "init", "-q")
    git(ws, "add", "-A")
    git(ws, "commit", "-qm", "baseline")
    git(ws, "tag", "-f", "_swegemma_baseline")
    return ws


def watcher_namespace() -> dict:
    g = {"Path": Path, "SNAPSHOT_EVERY_SECONDS": 1}
    exec(ladder_cells.WATCHER, g)
    return g


def test_watcher_snapshots_the_agent_workspace_when_it_changes(tmp_path: Path) -> None:
    g = watcher_namespace()
    root, out = tmp_path / "tmp", tmp_path / "snaps"
    root.mkdir()
    w = g["SnapshotWatcher"](out, root=root)
    w.started = time.time() - 1
    w.snap()                                      # no sandbox yet: nothing
    assert not out.exists()
    ws = fake_sandbox(root, "agent")
    w.snap()                                      # found: first snapshot (empty patch)
    w.snap()                                      # unchanged: no new file
    (ws / "a.py").write_text("x = 2\n")
    (ws / "new_mod.py").write_text("y = 3\n")     # untracked new source file
    w.snap()
    fake_sandbox(root, "verify")                  # the grading sandbox appears later: must be ignored
    (ws / "a.py").write_text("x = 4\n")
    w.snap()
    files = sorted(out.glob("*.patch"), key=lambda p: float(p.stem))
    assert len(files) == 3 and files[0].read_text() == ""
    assert "+x = 2" in files[1].read_text() and "new_mod.py" in files[1].read_text()
    assert "+x = 4" in files[2].read_text() and w.ws == ws


def test_watcher_thread_starts_and_stops(tmp_path: Path) -> None:
    g = watcher_namespace()
    root = tmp_path / "tmp"
    root.mkdir()
    w = g["SnapshotWatcher"](tmp_path / "snaps", every=1, root=root).start()
    fake_sandbox(root, "agent")
    time.sleep(2.5)
    stats = w.stop()
    assert stats["found_workspace"] and stats["snapshots"] >= 1


def test_watcher_keeps_the_last_snapshot_when_the_sandbox_is_gone(tmp_path: Path) -> None:
    import shutil
    g = watcher_namespace()
    root, out = tmp_path / "tmp", tmp_path / "snaps"
    root.mkdir()
    ws = fake_sandbox(root, "agent")
    w = g["SnapshotWatcher"](out, root=root)
    w.started = time.time() - 1
    (ws / "a.py").write_text("x = 9\n")
    w.snap()
    shutil.rmtree(ws.parent)                      # the harness tears the sandbox down after the agent finishes
    w.snap()
    files = list(out.glob("*.patch"))
    assert len(files) == 1 and "+x = 9" in files[0].read_text()


# ---- teacher runs: privileged hints for some bundles (LoRA self-distillation) ------------------------------------
def test_hint_bundles_carry_a_hint_per_task_and_the_run_cell_applies_it() -> None:
    hints = {"rich_3905": "The fix changes these files: rich/x.py.", "requests_7328": "h2"}
    nb, _ = B.build("t1", PAIRS, allow_dirty=True, hints={"v8": hints})
    tree = ast.parse(cells_of(nb)["bundles"])
    ladder = ast.literal_eval(next(n.value for n in tree.body if isinstance(n, ast.Assign)))
    assert ladder["bundles"]["v8"]["hints"] == hints and "hints" not in ladder["bundles"]["v8r1wf"]
    assert "dataclasses.replace(task, hints_text=" in cells_of(nb)["run"]


def test_hints_must_cover_every_task_of_the_bundle() -> None:
    with pytest.raises(ValueError, match="no hint"):
        B.build("t1", PAIRS, allow_dirty=True, hints={"v8": {"rich_3905": "h"}})


# ---- evaluation of a trained adapter: copied from the training notebook's output at run time --------------------
def test_adapter_bundles_get_the_training_kernel_as_input_and_a_setup_step() -> None:
    nb, meta = B.build("t1", PAIRS, allow_dirty=True, adapters={"v8": "main_lora"},
                       adapter_kernel="angelgldh/gemma4-lora-train")
    assert meta["kernel_sources"] == ["angelgldh/gemma4-lora-train"]
    tree = ast.parse(cells_of(nb)["bundles"])
    ladder = ast.literal_eval(next(n.value for n in tree.body if isinstance(n, ast.Assign)))
    assert ladder["bundles"]["v8"]["adapter"] == "main_lora" and "adapter" not in ladder["bundles"]["v8r1wf"]
    assert ladder["adapter_kernel"] == "angelgldh/gemma4-lora-train"
    setup = cells_of(nb)["setup"]
    assert "adapter_model.safetensors" in setup and "adapter: " in setup
    assert setup.index("assert got == spec['sha256']") < setup.index("adapter_model.safetensors")


def test_adapter_bundles_need_the_kernel() -> None:
    with pytest.raises(ValueError, match="adapter_kernel"):
        B.build("t1", PAIRS, allow_dirty=True, adapters={"v8": "main_lora"})


def test_the_vllm_cell_discovers_the_adapter_bundle_even_when_listed_second() -> None:
    nb, _ = B.build("t1", PAIRS, allow_dirty=True, adapters={"v8r1wf": "main_lora"},
                    adapter_kernel="angelgldh/gemma4-lora-train")
    setup = cells_of(nb)["setup"]
    assert "AGENT_DIR = next((AGENT_DIRS[n] for n, s in LADDER['bundles'].items() if s.get('adapter'))" in setup
