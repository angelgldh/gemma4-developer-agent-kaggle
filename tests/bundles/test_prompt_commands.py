"""Spec for the copy-paste shell commands that ladder prompts hand the model (v8v verify, v8r5 before/after diff).

Each command is read from the bundle's prompt (so the test pins the exact text the model sees) and run on a synthetic
git repo standing in for /workspace. `timeout` is shimmed (macOS has none; the Linux sandbox does).
"""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

import pytest

from common.constants import REPO_ROOT

VARIANTS = REPO_ROOT / "experiments" / "variants"


def prompt_command(variant: str, marker: str) -> str:
    text = (VARIANTS / variant / "prompts" / "system.md").read_text()
    blocks = re.findall(r"```\n(.*?)\n```", text, re.S)
    return next(b for b in blocks if marker in b)


@pytest.fixture
def repo(tmp_path: Path) -> tuple[Path, dict]:
    ws = tmp_path / "workspace"
    (ws / "tests").mkdir(parents=True)
    (ws / "a.py").write_text("def f():\n    return 1\n")
    (ws / "tests" / "test_a.py").write_text("from a import f\n\n\ndef test_f():\n    assert f() == 2\n")
    for cmd in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "base"]):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *cmd], cwd=ws, check=True)
    shim = tmp_path / "bin"
    shim.mkdir()
    (shim / "timeout").write_text('#!/bin/sh\nshift\nexec "$@"\n')
    (shim / "timeout").chmod(0o755)
    import sys
    env = {**os.environ, "PATH": f"{shim}:{Path(sys.executable).parent}:{os.environ['PATH']}",
           "PYTHONDONTWRITEBYTECODE": "1", "TMPDIR": str(tmp_path)}
    return ws, env


def run(cmd: str, ws: Path, env: dict, tmp: Path) -> str:
    cmd = cmd.replace("/workspace", str(ws)).replace("/tmp/", f"{tmp}/")
    return subprocess.run(["bash", "-c", cmd], cwd=ws, env=env, capture_output=True, text=True).stdout


def test_verify_command_reports_each_exit_case(repo, tmp_path: Path) -> None:
    ws, env = repo
    cmd = prompt_command("v8v", "PYTEST_EXIT").replace("path/to/edited.py", "a.py")
    target = cmd.replace("tests/test_target.py", "tests/test_a.py")
    assert "PYTEST_EXIT=1" in run(target, ws, env, tmp_path) and "FAILED" in run(target, ws, env, tmp_path)
    (ws / "a.py").write_text("def f():\n    return 2  # fixed\n")
    assert "PYTEST_EXIT=0" in run(target, ws, env, tmp_path)
    missing = cmd.replace("tests/test_target.py", "tests/test_missing.py")
    assert "PYTEST_EXIT=4" in run(missing, ws, env, tmp_path)                 # could not run
    (ws / "a.py").write_text("def f(:\n")
    proc = subprocess.run(["bash", "-c", target.replace("/tmp/", f"{tmp_path}/")], cwd=ws, env=env,
                          capture_output=True, text=True)
    assert "SyntaxError" in proc.stderr and "FAILED" not in proc.stdout     # pytest skipped, no stale output


def test_before_after_diff_leaves_the_workspace_as_it_was(repo, tmp_path: Path) -> None:
    ws, env = repo
    (tmp_path / "repro.py").write_text(f"import sys\nsys.path.insert(0, {str(ws)!r})\nfrom a import f\nprint(f())\n")
    (ws / "a.py").write_text("def f():\n    return 2\n")                      # the agent's edit (unstaged)
    (ws / "new_mod.py").write_text("X = 1\n")                                 # a new source file (untracked)
    out = run(prompt_command("v8r5", "git stash"), ws, env, tmp_path)
    assert "< 1" in out and "> 2" in out                                      # original vs patched behaviour
    assert (ws / "a.py").read_text() == "def f():\n    return 2\n" and (ws / "new_mod.py").exists()
    stash = subprocess.run(["git", "stash", "list"], cwd=ws, capture_output=True, text=True).stdout
    assert stash == ""                                                         # nothing left behind


def test_before_after_diff_without_an_edit_is_harmless(repo, tmp_path: Path) -> None:
    ws, env = repo
    (tmp_path / "repro.py").write_text("print('same')\n")
    run(prompt_command("v8r5", "git stash"), ws, env, tmp_path)
    status = subprocess.run(["git", "status", "--short"], cwd=ws, capture_output=True, text=True).stdout
    assert status == "" and (ws / "a.py").read_text() == "def f():\n    return 1\n"
