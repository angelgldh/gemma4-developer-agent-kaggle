"""Spec for the helper scripts shipped inside bundle skills (`<bundle>/skills/<name>/scripts/*.py`).

The scripts run in the task sandbox through ADK's `run_skill_script`, which first changes into a temp folder holding
the skill files. So every script must find the repo from `--repo`, else `$PWD` (the workspace), else `/workspace`,
use the standard library only, and write nothing into the repo. Each test runs a script on a synthetic git repo,
both ways. Scripts are discovered in `submission/` and every `experiments/variants/*`; a script without a test here
fails `test_every_script_has_a_test`.
"""

from __future__ import annotations

import ast
import os
import subprocess
import sys
from pathlib import Path

import pytest

from common.constants import REPO_ROOT, SUBMISSION_DIR

BUNDLES = [SUBMISSION_DIR, *sorted((REPO_ROOT / "experiments" / "variants").glob("*/"))]
SCRIPTS = sorted(p for b in BUNDLES for p in b.glob("skills/*/scripts/*.py"))
TESTED = {"outline_file.py", "find_related_tests.py", "check_patch.py"}


def script(name: str) -> list[Path]:
    return [p for p in SCRIPTS if p.name == name]


def ids(paths: list[Path]) -> list[str]:
    return [str(p.relative_to(REPO_ROOT)) for p in paths]


def git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    r = tmp_path / "repo"
    (r / "pkg").mkdir(parents=True)
    (r / "tests").mkdir()
    (r / "pkg" / "__init__.py").write_text("")
    (r / "pkg" / "padding.py").write_text(
        "X = 1\n\n\nclass Padding:\n    def __init__(self, v):\n        self.v = v\n\n"
        "    async def render(self):\n        return self.v\n\n\ndef pad(text):\n    return Padding(text)\n")
    (r / "pkg" / "other.py").write_text("def other():\n    return 2\n")
    (r / "tests" / "test_padding.py").write_text("from pkg.padding import Padding\n\ndef test_p():\n    assert Padding(1)\n")
    (r / "tests" / "test_misc.py").write_text("import pkg.other\n\ndef test_o():\n    assert pkg.other.other()\n")
    (r / "tests" / "test_uses_pad.py").write_text("from pkg import padding\n\ndef test_pad():\n    padding.pad('x')\n")
    git(r, "init", "-q")
    git(r, "-c", "user.email=t@t", "-c", "user.name=t", "add", ".")
    git(r, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "init")
    return r


def run(path: Path, repo: Path, *args: str, via_pwd: bool = False, tmp: Path | None = None) -> subprocess.CompletedProcess:
    """Run a script either with --repo, or like the sandbox does: cwd = a temp dir, $PWD = the repo."""
    env = {k: v for k, v in os.environ.items() if k != "PWD"}
    if via_pwd:
        cwd = tmp or repo.parent
        env["PWD"] = str(repo)
        cmd = [sys.executable, str(path), *args]
    else:
        cwd = repo.parent
        cmd = [sys.executable, str(path), "--repo", str(repo), *args]
    return subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, timeout=60)


def test_every_script_has_a_test() -> None:
    assert {p.name for p in SCRIPTS} <= TESTED, "add a test for each new skill script"


@pytest.mark.parametrize("path", SCRIPTS, ids=ids(SCRIPTS))
def test_scripts_use_the_standard_library_only(path: Path) -> None:
    tree = ast.parse(path.read_text())
    mods = {n.names[0].name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import)}
    mods |= {n.module.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module and n.level == 0}
    assert mods - {"__future__"} <= set(sys.stdlib_module_names), mods - set(sys.stdlib_module_names)


# ---- outline_file.py ------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("path", script("outline_file.py"), ids=ids(script("outline_file.py")))
@pytest.mark.parametrize("via_pwd", [False, True])
def test_outline_lists_definitions_with_lines(path: Path, repo: Path, tmp_path: Path, via_pwd: bool) -> None:
    r = run(path, repo, "pkg/padding.py", via_pwd=via_pwd, tmp=tmp_path)
    assert r.returncode == 0, r.stderr
    for part in ("class Padding", "def __init__", "async def render", "def pad", "L4", "L12"):
        assert part in r.stdout, (part, r.stdout)
    assert subprocess.run(["git", "status", "--porcelain"], cwd=repo, capture_output=True, text=True).stdout == ""


@pytest.mark.parametrize("path", script("outline_file.py"), ids=ids(script("outline_file.py")))
def test_outline_reports_a_missing_file(path: Path, repo: Path) -> None:
    r = run(path, repo, "pkg/nope.py")
    assert r.returncode != 0 and "not found" in (r.stdout + r.stderr).lower()


# ---- find_related_tests.py ----------------------------------------------------------------------------------------
@pytest.mark.parametrize("path", script("find_related_tests.py"), ids=ids(script("find_related_tests.py")))
@pytest.mark.parametrize("via_pwd", [False, True])
def test_related_tests_rank_importers_first(path: Path, repo: Path, tmp_path: Path, via_pwd: bool) -> None:
    r = run(path, repo, "pkg/padding.py", via_pwd=via_pwd, tmp=tmp_path)
    assert r.returncode == 0, r.stderr
    lines = r.stdout.splitlines()
    ranked = [ln for ln in lines if "tests/test_" in ln]
    assert ranked and "tests/test_padding.py" in ranked[0]
    assert any("tests/test_uses_pad.py" in ln for ln in ranked)
    assert not any("tests/test_misc.py" in ln for ln in ranked)
    assert "pytest" in r.stdout                                   # prints a command to run them


# ---- check_patch.py -------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("path", script("check_patch.py"), ids=ids(script("check_patch.py")))
def test_check_patch_clean_edit_is_ok(path: Path, repo: Path, tmp_path: Path) -> None:
    (repo / "pkg" / "other.py").write_text("def other():\n    return 3\n")
    r = run(path, repo, via_pwd=True, tmp=tmp_path)
    assert r.returncode == 0 and "OK" in r.stdout and "pkg/other.py" in r.stdout, r.stdout + r.stderr


@pytest.mark.parametrize("path", script("check_patch.py"), ids=ids(script("check_patch.py")))
def test_check_patch_flags_problems(path: Path, repo: Path) -> None:
    (repo / "pkg" / "other.py").write_text("def other(:\n    return 3\n")       # syntax error
    (repo / "tests" / "test_misc.py").write_text("def test_o():\n    pass\n")    # test edit (stripped)
    (repo / "core").write_bytes(b"\x00\x01binary")                              # stray binary file
    (repo / "scratch.py").write_text("print(1)\n")                              # stray scratch file
    (repo / ".adk_exec_1234abcd.py").write_text("# the executor's own temp file\n")
    r = run(path, repo)
    out = r.stdout
    assert "FIX BEFORE SUBMIT" in out
    for part in ("SYNTAX", "pkg/other.py", "TEST FILE", "tests/test_misc.py", "UNTRACKED", "core", "scratch.py"):
        assert part in out, (part, out)
    assert ".adk_exec_" not in out
    assert not (repo / "pkg" / "__pycache__").exists()                          # wrote nothing into the repo


@pytest.mark.parametrize("path", script("check_patch.py"), ids=ids(script("check_patch.py")))
def test_check_patch_flags_an_empty_patch(path: Path, repo: Path) -> None:
    r = run(path, repo)
    assert "EMPTY" in r.stdout and "FIX BEFORE SUBMIT" in r.stdout
