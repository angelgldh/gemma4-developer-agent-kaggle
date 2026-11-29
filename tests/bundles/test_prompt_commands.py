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


# ---- ladder session 3: s3r0 keeps the session 2 commands verbatim; s3r1c adds the cases template + extended verify --
def test_s3r0_carries_the_session_2_commands_unchanged() -> None:
    assert prompt_command("s3r0", "PYTEST_EXIT") == prompt_command("v8v", "PYTEST_EXIT")
    assert prompt_command("s3r0", "git stash") == prompt_command("v8r5", "git stash")


def cases_command(case_lines: str) -> str:
    cmd = prompt_command("s3r1c", "cat > /tmp/cases.py")
    head, _, tail = cmd.partition("# cases\n")
    return head + "# cases\n" + case_lines + tail[tail.index("EOF"):]


def test_s3r1c_cases_template_prints_case_lines_with_the_exception(repo, tmp_path: Path) -> None:
    ws, env = repo
    (ws / "a.py").write_text("def f(x=None):\n    if x is None:\n        raise ValueError('')\n    return 1\n")
    out = run(cases_command('from a import f\ncase("none", lambda: f(), 1)\ncase("one", lambda: f(5), 1)\n'
                            'case("raises", lambda: f(), ValueError)\n'), ws, env, tmp_path)
    assert "CASE none: expected 1, got ValueError('') at " in out and "a.py:3 -> FAIL" in out
    assert "CASE one: expected 1, got 1 -> PASS" in out
    assert "CASE raises: expected <class 'ValueError'>, got ValueError('')" in out and out.count("-> PASS") == 2


def test_s3r1c_verify_shows_the_first_traceback_and_keeps_notes(repo, tmp_path: Path) -> None:
    ws, env = repo
    (tmp_path / "cases.py").write_text("print('CASE x: expected 1, got 1 -> PASS')\n")
    cmd = prompt_command("s3r1c", "PYTEST_EXIT").replace("path/to/edited.py", "a.py")
    cmd = cmd.replace("tests/test_target.py", "tests/test_a.py")
    out = run(cmd, ws, env, tmp_path)
    assert "PYTEST_EXIT=1" in out and "FAILED tests/test_a.py::test_f" in out
    assert "assert 1 == 2" in out                                              # the short traceback
    assert "VERIFY: PYTEST_EXIT=1, 1 cases pass" in out                        # the notes line, printed back
    (ws / "a.py").write_text("def f():\n    return 2\n")
    out = run(cmd, ws, env, tmp_path)
    assert "PYTEST_EXIT=0" in out and out.count("VERIFY: PYTEST_EXIT=") == 2   # notes accumulate
    assert subprocess.run(["git", "status", "--short"], cwd=ws, capture_output=True, text=True).stdout == " M a.py\n"


def test_s3r1c_before_after_uses_the_cases(repo, tmp_path: Path) -> None:
    ws, env = repo
    (tmp_path / "cases.py").write_text(f"import sys\nsys.path.insert(0, {str(ws)!r})\nfrom a import f\nprint(f())\n")
    (ws / "a.py").write_text("def f():\n    return 2\n")
    out = run(prompt_command("s3r1c", "git stash"), ws, env, tmp_path)
    assert "< 1" in out and "> 2" in out


# ---- v8r5c: v8r5 (6-min cap) with the s3r1c cases template as its only change --------------------------------------
def test_v8r5c_uses_the_s3r1c_cases_and_keeps_the_rest_of_v8r5() -> None:
    assert prompt_command("v8r5c", "cat > /tmp/cases.py") == prompt_command("s3r1c", "cat > /tmp/cases.py")
    assert prompt_command("v8r5c", "git stash") == prompt_command("s3r1c", "git stash")
    assert "/tmp/repro.py" not in prompt_command("v8r5c", "git stash")
