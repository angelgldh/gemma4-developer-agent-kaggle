"""Spec for the playground's scratchpad and stages cells (stage-by-stage exploration and scoring, no agent).

The cell is executed from the playground notebook with the names the earlier cells define (SOURCE, PUBLIC_TASKS,
SNAPSHOTS_DIR, TASKS_PATH, WORKING_DIR, server_instance), on a synthetic repository with a known bug and its fix.
"""

from __future__ import annotations

import json
import subprocess
import tarfile
from pathlib import Path

import pandas as pd
import pytest
from tests.utils.test_notebooks import code_cells

from common.constants import PLAYGROUND_NOTEBOOK

TASK = "pkg_1"
BUGGY = "def add(a, b):\n    \"\"\"Sum.\"\"\"\n    return a - b\n\n\nclass Calc:\n    unit = 'x'\n\n    def twice(self, a):\n        return add(a, a)\n"
FIXED = BUGGY.replace("return a - b", "return a + b")
TEST_FILE = "from pkg.core import add\n\n\ndef test_add():\n    assert add(1, 1) == 2\n"

ISSUE = "`add` returns the wrong result: add(2, 3) gives -1, so `Calc` doubles wrongly."
HIDDEN_TEST = "from pkg.core import add\n\n\ndef test_add_sums():\n    assert add(2, 3) == 5\n"
RIGHT_FIX = "```python\n### pkg/core.py\n<<<<<<< SEARCH\n    return a - b\n=======\n    return a + b\n>>>>>>> REPLACE\n```"
WRONG_FIX = "FILE: pkg/core.py\n<<<<<<< SEARCH\n    return a - b\n=======\n    return a * b\n>>>>>>> REPLACE\n"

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
    (repo / "tests" / "test_hidden.py").write_text(HIDDEN_TEST)            # the task's hidden test (new file)
    git(repo, "add", "-N", "tests/test_hidden.py")
    test_patch = git(repo, "diff")
    git(repo, "rm", "-q", "--cached", "tests/test_hidden.py")
    (repo / "tests" / "test_hidden.py").unlink()
    snaps = tmp_path / "snapshots"
    snaps.mkdir()
    with tarfile.open(snaps / f"{TASK}.tgz", "w:gz") as tf:
        tf.add(repo, arcname=".")
    tasks = tmp_path / "tasks.jsonl"
    # stored like the competition data: without the final newline (git apply rejects that as corrupt)
    tasks.write_text(json.dumps({"instance_id": TASK, "patch": ref_patch.rstrip("\n"), "test_patch": test_patch.rstrip("\n"),
                                 "problem_statement": ISSUE}) + "\n")
    g = {"SOURCE": "public", "PUBLIC_TASKS": {TASK: object()}, "SNAPSHOTS_DIR": snaps, "TASKS_PATH": tasks,
         "WORKING_DIR": tmp_path / "working", "server_instance": None, "INFERENCE_API_KEY": "EMPTY",
         "pd": pd, "display": print}
    cells = code_cells(PLAYGROUND_NOTEBOOK)
    exec(cells["scratchpad"], g)
    exec(cells["stages"], g)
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


# ---- stages: locating, patching, verifying ---------------------------------------------------------------------------
def clean(scratch) -> bool:
    root = scratch["sp_repo"](TASK)
    return git(root, "status", "--porcelain") == "" and (root / "pkg" / "core.py").read_text() == BUGGY


def test_gold_locations_name_the_function_the_fix_changes(scratch):
    assert scratch["gold_locations"](TASK) == {"pkg/core.py": {"add"}}


@pytest.mark.parametrize("answer,files,elements", [
    ("```\npkg/core.py\nfunction: add\n```", 1, 1),
    ("- `pkg/core.py`\n  - function: `add`", 1, 1),                     # bullets and backticks
    ("pkg/core.py\nclass: Calc", 1, 0),                                # right file, wrong element
    ("pkg/other.py\nfunction: add", 0, 0),                             # wrong file
])
def test_check_locations(scratch, answer, files, elements):
    r = scratch["check_locations"](TASK, answer, show=False)
    assert (r["files_found"], r["elements_found"]) == (files, elements) and r["files_gold"] == 1


def test_code_for_and_oracle_code_show_numbered_lines(scratch):
    code = scratch["code_for"](TASK, "pkg/core.py\nfunction: Calc.twice")
    assert "    9     def twice(self, a):" in code and "return a - b" not in code
    oracle = scratch["oracle_code"](TASK)
    assert "    3     return a - b" in oracle and "twice" not in oracle


def test_stage_prompts(scratch):
    tests = scratch["stage_prompt"]("tests", TASK)
    assert ISSUE in tests and "# tests/test_core.py" in tests and "Issue reproduced" in tests   # examples found
    assert HIDDEN_TEST not in tests                                                               # never the answer
    files = scratch["stage_prompt"]("files", TASK)
    assert "core.py" in files and "test_core.py" not in files
    assert "def add(a, b):  # L1-3" in scratch["stage_prompt"]("elements", TASK, files=["pkg/core.py"])
    assert "<<<<<<< SEARCH" in scratch["stage_prompt"]("repair", TASK, code="X")
    with pytest.raises(ValueError):
        scratch["stage_prompt"]("nope", TASK)


@pytest.mark.parametrize("answer,verdict", [
    (RIGHT_FIX, "RESOLVED"),
    (WRONG_FIX, "FAILS"),
    (RIGHT_FIX.replace("return a - b", "return a - c", 1), "DOES_NOT_APPLY"),
    ("no edits here", "DOES_NOT_APPLY"),
])
def test_check_fix_runs_the_hidden_tests(scratch, answer, verdict):
    r = scratch["check_fix"](TASK, answer, show_output=False)
    assert r["verdict"] == verdict and clean(scratch)
    if verdict == "RESOLVED":
        assert Path(r["patch_file"]).read_text().count("+    return a + b") == 1


def test_check_select_compares_the_pick_with_the_truth(scratch):
    r = scratch["check_select"](TASK, [WRONG_FIX, RIGHT_FIX], [GOOD_TEST], show=False)
    assert r["picked"] == 1 and r["resolving"] == [1]
    assert [row["tests_passed"] for row in r["rows"]] == [0, 1] and clean(scratch)


def test_grading_says_ungradable_when_the_reference_fix_fails_here_too(scratch):
    assert scratch["gradable_here"]([TASK]) == [TASK]
    scratch["_SP_GRADABLE"][TASK] = False          # as if a test dependency were missing in this notebook
    assert scratch["check_fix"](TASK, WRONG_FIX, show_output=False)["verdict"] == "UNGRADABLE"
    assert scratch["check_fix"](TASK, RIGHT_FIX, show_output=False)["verdict"] == "RESOLVED"
    assert clean(scratch)


def test_long_spans_show_signatures_and_the_changed_lines(scratch):
    scratch["SP_MAX_SPAN"] = 2
    oracle = scratch["oracle_code"](TASK)
    assert "long: signatures + changed regions" in oracle and "    3     return a - b" in oracle
    calc = scratch["code_for"](TASK, "pkg/core.py\nclass: Calc")
    assert "    6 class Calc:" in calc and "    9     def twice(self, a):" in calc and "return add(a, a)" not in calc


def test_test_examples_fall_back_to_files_mentioning_the_issue(scratch):
    root = scratch["sp_repo"](TASK)
    (root / "tests" / "test_doubles.py").write_text("# checks Calc doubling\n")
    scratch["_SP_DEFS"][TASK] = {}                 # no source file defines the issue's names
    assert scratch["related_test_files"](TASK) == ["tests/test_doubles.py"]


# ---- v7 experiment step scored without a model -----------------------------------------------------------------------
PROBE_SCRIPT = (Path(__file__).resolve().parents[2] / "experiments" / "variants" / "v7" / "skills"
                / "step1-run-the-issue-examples" / "scripts" / "issue_probe.py")
ISSUE_WITH_EXAMPLE = ("`add` is wrong:\n\n```python\nfrom pkg.core import add\nprint(add(2, 3))\n```\n\n"
                      "Expected output:\n\n```\n5\n```\n")


def test_check_probe_scores_the_experiment_step(scratch):
    scratch["_sp_row"](TASK)["problem_statement"] = ISSUE_WITH_EXAMPLE
    r = scratch["check_probe"](TASK, script=PROBE_SCRIPT, show=False)
    assert r["verdict"] == "VALID" and r["before"]["bug_shown"] == 1 and r["after"]["now_expected"] == 1
    assert clean(scratch) and not (scratch["sp_repo"](TASK) / ".git" / "v7_probe").exists()


def test_check_probe_without_an_example(scratch):
    r = scratch["check_probe"](TASK, script=PROBE_SCRIPT, show=False)          # ISSUE has no code block
    assert r["verdict"] == "NO_EXAMPLE" and clean(scratch)
