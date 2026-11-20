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
TESTED = {"outline_file.py", "find_related_tests.py", "check_patch.py", "repro_gate.py", "p2p_baseline.py",
          "candidates.py"}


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


# ---- repro_gate.py: the fail-before / pass-after gate (K Prize style), with an attempt limit ----------------------
REPRO_OK = "from pkg.padding import pad\nassert pad('x').v == 'X', pad('x').v\nprint('CHECK_OK')\n"  # fails until fixed
REPRO_PASSES = "from pkg.padding import pad\nassert pad('x').v == 'x'\n"                          # already passes
REPRO_BROKEN = "from pkg.nothing import pad\nassert pad('x')\n"                                                  # setup error


def gate(path: Path, repo: Path, tmp: Path, phase: str, body: str | None = None) -> subprocess.CompletedProcess:
    test = tmp / "repro_test.py"
    if body is not None:
        test.write_text(body)
    return run(path, repo, phase, "--test", str(test), "--state", str(tmp / "repro_state.json"), "--timeout", "20")


@pytest.mark.parametrize("path", script("repro_gate.py"), ids=ids(script("repro_gate.py")))
def test_repro_gate_accepts_an_assertion_failure_then_sees_the_fix(path: Path, repo: Path, tmp_path: Path) -> None:
    r = gate(path, repo, tmp_path, "before", REPRO_OK)
    assert "REPRO_GATE phase=before status=FAILS_AS_EXPECTED" in r.stdout, r.stdout + r.stderr
    (repo / "pkg" / "padding.py").write_text((repo / "pkg" / "padding.py").read_text().replace(
        "return Padding(text)", "return Padding(text.upper())"))
    r = gate(path, repo, tmp_path, "after")
    assert "REPRO_GATE phase=after status=FIXED" in r.stdout, r.stdout + r.stderr


@pytest.mark.parametrize("path", script("repro_gate.py"), ids=ids(script("repro_gate.py")))
def test_repro_gate_gives_up_after_two_bad_attempts(path: Path, repo: Path, tmp_path: Path) -> None:
    r1 = gate(path, repo, tmp_path, "before", REPRO_PASSES)
    assert "status=PASSES_ALREADY" in r1.stdout and "NO_REPRO" not in r1.stdout
    r2 = gate(path, repo, tmp_path, "before", REPRO_BROKEN)
    assert "status=TEST_ERROR" in r2.stdout and "decision=NO_REPRO" in r2.stdout, r2.stdout
    after = gate(path, repo, tmp_path, "after")
    assert "reproduced=no" in after.stdout                     # a later "after" knows there was no valid repro


@pytest.mark.parametrize("path", script("repro_gate.py"), ids=ids(script("repro_gate.py")))
def test_repro_gate_times_out_cleanly(path: Path, repo: Path, tmp_path: Path) -> None:
    test = tmp_path / "repro_test.py"
    test.write_text("import time\ntime.sleep(30)\nassert True\n")
    r = run(path, repo, "before", "--test", str(test), "--state", str(tmp_path / "s.json"), "--timeout", "2")
    assert "status=TIMEOUT" in r.stdout and r.returncode == 0


# ---- p2p_baseline.py: existing tests that pass before the edit must still pass after --------------------------------
def p2p(path: Path, repo: Path, tmp: Path, *args: str, env_extra: dict | None = None) -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items() if k != "PWD"} | (env_extra or {})
    cmd = [sys.executable, str(path), *args, "--repo", str(repo), "--state", str(tmp / "p2p.json"), "--timeout", "60"]
    return subprocess.run(cmd, cwd=repo.parent, env=env, capture_output=True, text=True, timeout=120)


@pytest.mark.parametrize("path", script("p2p_baseline.py"), ids=ids(script("p2p_baseline.py")))
def test_p2p_baseline_catches_a_regression(path: Path, repo: Path, tmp_path: Path) -> None:
    r = p2p(path, repo, tmp_path, "save", "pkg/padding.py")
    assert "P2P_BASELINE saved=2" in r.stdout and "tests/test_padding.py" in r.stdout, r.stdout + r.stderr
    assert "P2P_CHECK new_failures=0" in p2p(path, repo, tmp_path, "check").stdout
    (repo / "pkg" / "padding.py").write_text("def pad(text):\n    raise ValueError(text)\n")
    r = p2p(path, repo, tmp_path, "check")
    assert "P2P_CHECK new_failures=2" in r.stdout and "test_p" in r.stdout, r.stdout
    assert not list(repo.rglob("__pycache__")) and not (repo / ".pytest_cache").exists()


@pytest.mark.parametrize("path", script("p2p_baseline.py"), ids=ids(script("p2p_baseline.py")))
def test_p2p_baseline_reports_a_masked_pytest(path: Path, repo: Path, tmp_path: Path) -> None:
    shim = tmp_path / "shim" / "pytest"
    shim.mkdir(parents=True)
    (shim / "__init__.py").write_text("")
    (shim / "__main__.py").write_text("import sys\nprint('pytest is disabled in this environment', file=sys.stderr)\n"
                                      "sys.exit(1)\n")
    r = p2p(path, repo, tmp_path, "save", "pkg/padding.py", env_extra={"PYTHONPATH": str(tmp_path / "shim")})
    assert "P2P_UNAVAILABLE" in r.stdout and r.returncode == 0, r.stdout + r.stderr


# ---- candidates.py: apply SEARCH/REPLACE candidates, test each, pick the best -----------------------------------
SR_GOOD = "FILE: pkg/padding.py\n<<<<<<< SEARCH\n    return Padding(text)\n=======\n    return Padding(text.upper())\n>>>>>>> REPLACE\n"
SR_BREAKS = "FILE: pkg/padding.py\n<<<<<<< SEARCH\n    return Padding(text)\n=======\n    raise ValueError(text)\n>>>>>>> REPLACE\n"
SR_NO_MATCH = "FILE: pkg/padding.py\n<<<<<<< SEARCH\n    return Nothing(text)\n=======\n    return 1\n>>>>>>> REPLACE\n"


@pytest.mark.parametrize("path", script("candidates.py"), ids=ids(script("candidates.py")))
def test_candidates_pick_the_one_that_fixes_without_regressions(path: Path, repo: Path, tmp_path: Path) -> None:
    gate_script = path.parent / "repro_gate.py"
    base_script = path.parent / "p2p_baseline.py"
    assert gate_script.exists() and base_script.exists()       # shipped next to candidates.py
    (tmp_path / "repro_test.py").write_text(REPRO_OK)
    common = ["--tmp", str(tmp_path), "--repo", str(repo)]
    subprocess.run([sys.executable, str(gate_script), "before", "--repo", str(repo), "--test", str(tmp_path / "repro_test.py"),
                    "--state", str(tmp_path / "repro_state.json")], capture_output=True, text=True, check=True)
    subprocess.run([sys.executable, str(base_script), "save", "pkg/padding.py", "--repo", str(repo),
                    "--state", str(tmp_path / "p2p_baseline.json")], capture_output=True, text=True, check=True)
    for name, body in (("good", SR_GOOD), ("breaks", SR_BREAKS), ("nomatch", SR_NO_MATCH)):
        (tmp_path / f"cand_{name}.sr").write_text(body)
    r = subprocess.run([sys.executable, str(path), "try", "breaks", "good", "nomatch", *common],
                       capture_output=True, text=True, timeout=180)
    out = r.stdout
    assert "CANDIDATE name=good applied=yes repro=FIXED" in out, out + r.stderr
    assert "CANDIDATE name=nomatch applied=no" in out
    assert "name=breaks applied=yes" in out and "p2p_new=0" not in out.split("name=breaks")[1].splitlines()[0]
    status = subprocess.run(["git", "status", "--porcelain"], cwd=repo, capture_output=True, text=True).stdout
    assert status == "", status                               # every try is reset
    r = subprocess.run([sys.executable, str(path), "pick", *common], capture_output=True, text=True, timeout=60)
    assert "PICKED name=good" in r.stdout, r.stdout + r.stderr
    assert "text.upper()" in (repo / "pkg" / "padding.py").read_text()


def test_zz_scripts_leave_no_bytecode_in_bundles() -> None:
    """Runs last: importing sibling scripts must not write __pycache__/*.pyc (a disallowed bundle file type)."""
    leftovers = [p for b in BUNDLES for p in b.rglob("*.pyc")]
    assert leftovers == [], leftovers


@pytest.mark.parametrize("path", script("repro_gate.py"), ids=ids(script("repro_gate.py")))
def test_repro_gate_rejects_an_empty_or_assert_free_test(path: Path, repo: Path, tmp_path: Path) -> None:
    r = gate(path, repo, tmp_path, "before", "")                           # `touch /tmp/repro_test.py`
    assert "status=TEST_MISSING" in r.stdout, r.stdout
    r = gate(path, repo, tmp_path, "after", "print('hello')\n")            # no assert: proves nothing
    assert "status=TEST_MISSING" in r.stdout and "FIXED" not in r.stdout, r.stdout


@pytest.mark.parametrize("path", script("repro_gate.py"), ids=ids(script("repro_gate.py")))
def test_repro_gate_recovers_a_test_written_into_the_repo(path: Path, repo: Path, tmp_path: Path) -> None:
    # write_file("/tmp/repro_test.py") lands in /workspace/tmp/repro_test.py: move it to /tmp, out of the patch
    (tmp_path / "repro_test.py").write_text("")
    (repo / "tmp").mkdir()
    (repo / "tmp" / "repro_test.py").write_text(REPRO_OK)
    r = gate(path, repo, tmp_path, "before")
    assert "status=FAILS_AS_EXPECTED" in r.stdout and "moved" in r.stdout, r.stdout
    assert not (repo / "tmp").exists() and (tmp_path / "repro_test.py").read_text() == REPRO_OK
