"""Spec for the notebooks' scratchpad cell (stage-by-stage exploration without the agent).

The cell is executed from the debug notebook with the names the earlier cells define (SOURCE, PUBLIC_TASKS,
SNAPSHOTS_DIR, TASKS_PATH, WORKING_DIR, server_instance), on a synthetic repository with a known bug and its fix.
"""

from __future__ import annotations

import json
import subprocess
import tarfile
from pathlib import Path

import pytest
from tests.utils.test_notebooks import code_cells

from common.constants import PRIVATE_BENCH_NOTEBOOK

TASK = "pkg_1"
BUGGY = "def add(a, b):\n    \"\"\"Sum.\"\"\"\n    return a - b\n\n\nclass Calc:\n    unit = 'x'\n\n    def twice(self, a):\n        return add(a, a)\n"
FIXED = BUGGY.replace("return a - b", "return a + b")
TEST_FILE = "from pkg.core import add\n\n\ndef test_add():\n    assert add(1, 1) == 2\n"

GOOD_TEST = ("from pkg.core import add\n"
             "try:\n    assert add(2, 3) == 5\n    print('Issue resolved')\n"
             "except AssertionError:\n    print('Issue reproduced')\n")


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=cwd, check=True,
                          capture_output=True, text=True).stdout


@pytest.fixture
def scratch(tmp_path: Path) -> dict:
    repo = tmp_path / "build" / "repo"
    (repo / "pkg").mkdir(parents=True)
    (repo / "tests").mkdir()
    (repo / "pkg" / "__init__.py").write_text("")
    (repo / "pkg" / "core.py").write_text(BUGGY)
    (repo / "tests" / "test_core.py").write_text(TEST_FILE)
    git(repo, "init", "-q")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "base")
    (repo / "pkg" / "core.py").write_text(FIXED)
    ref_patch = git(repo, "diff")
    git(repo, "checkout", "-q", "--", ".")
    snaps = tmp_path / "snapshots"
    snaps.mkdir()
    with tarfile.open(snaps / f"{TASK}.tgz", "w:gz") as tf:
        tf.add(repo, arcname=".")
    tasks = tmp_path / "tasks.jsonl"
    # stored like the competition data: without the final newline (git apply rejects that as corrupt)
    tasks.write_text(json.dumps({"instance_id": TASK, "patch": ref_patch.rstrip("\n"), "test_patch": ""}) + "\n")
    g = {"SOURCE": "public", "PUBLIC_TASKS": {TASK: object()}, "SNAPSHOTS_DIR": snaps, "TASKS_PATH": tasks,
         "WORKING_DIR": tmp_path / "working", "server_instance": None, "INFERENCE_API_KEY": "EMPTY"}
    exec(code_cells(PRIVATE_BENCH_NOTEBOOK)["scratchpad"], g)
    return g


def test_repo_is_unpacked_once_as_a_clean_git_repo(scratch):
    root = scratch["sp_repo"](TASK)
    assert (root / "pkg" / "core.py").read_text() == BUGGY
    assert git(root, "status", "--porcelain") == ""
    assert scratch["sp_repo"](TASK) == root


def test_tree_separates_source_and_tests(scratch, capsys):
    scratch["show_tree"](TASK)
    src = capsys.readouterr().out
    assert "pkg/\n    __init__.py\n    core.py" in src and "test_core.py" not in src
    scratch["show_tree"](TASK, tests=True)
    assert "tests/\n    test_core.py" in capsys.readouterr().out


def test_skeleton_shows_signatures_and_line_ranges_not_bodies(scratch):
    sk = scratch["render_skeleton"](BUGGY, "pkg/core.py")
    assert "def add(a, b):  # L1-3" in sk and "class Calc:  # L6-10" in sk
    assert "    def twice(self, a):  # L9-10" in sk and "    unit = ...  # L7-7" in sk
    assert "x: int  # L1-1" in scratch["render_skeleton"]("x: int\n")
    assert "return a - b" not in sk and "..." in sk


def test_tests_importing_a_module(scratch):
    root = scratch["sp_repo"](TASK)
    assert scratch["tests_importing"](root, "pkg.core") == ["tests/test_core.py"]
    assert scratch["tests_importing"](root, "pkg") == ["tests/test_core.py"]
    assert scratch["tests_importing"](root, "other") == []


@pytest.mark.parametrize("code,verdict", [
    (GOOD_TEST, "VALID"),
    ("```python\nfrom pkg.core import add\nassert add(2, 3) == 5\n```", "VALID"),       # assert style, fenced answer
    ("from pkg.core import add\nassert add(2, 2) == 0\n", "DOES"),                        # passes on the buggy code
    ("from pkg.core import add\nassert add(2, 3) == 6\n", "WRONG"),                       # fails before and after
    ("from pkg.missing import add\n", "BROKEN"),                                          # wrong repo import: test's fault
    ("import some_third_party_pkg_xyz\n", "ENV"),                                        # not installed here
])
def test_check_test_verdicts(scratch, code, verdict):
    assert scratch["check_test"](TASK, code, show_output=False)["verdict"] == verdict
    root = scratch["sp_repo"](TASK)
    assert git(root, "status", "--porcelain") == "" and (root / "pkg" / "core.py").read_text() == BUGGY


def test_scratchpad_refuses_held_out_tasks(scratch):
    scratch["SOURCE"] = "ood45"
    with pytest.raises(AssertionError, match="held out"):
        scratch["sp_repo"](TASK)


def test_ask_needs_the_model_server(scratch):
    with pytest.raises(AssertionError, match="vLLM"):
        scratch["ask"]("hi")
