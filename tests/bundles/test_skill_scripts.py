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
          "candidates.py", "issue_probe.py", "fixloop.py"}
FLAT_ARG_BUNDLES = ("v7a", "v7")      # bundles whose scripts take --name value (args as an object of plain strings)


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


# ---- flat string arguments (v7a, v7): run_skill_script(args={"path": "..."}) arrives as --path ... ----------------
def flat(name: str) -> list[Path]:
    return [p for p in script(name) if p.parents[3].name in FLAT_ARG_BUNDLES]


@pytest.mark.parametrize("path", flat("outline_file.py") + flat("find_related_tests.py"),
                         ids=ids(flat("outline_file.py") + flat("find_related_tests.py")))
@pytest.mark.parametrize("via_pwd", [False, True])
def test_flat_path_option_equals_the_positional_file(path: Path, repo: Path, tmp_path: Path, via_pwd: bool) -> None:
    positional = run(path, repo, "pkg/padding.py", via_pwd=via_pwd, tmp=tmp_path)
    option = run(path, repo, "--path", "pkg/padding.py", via_pwd=via_pwd, tmp=tmp_path)
    assert option.returncode == 0 and option.stdout == positional.stdout and option.stdout.strip()


def test_flat_arg_bundles_exist_and_document_object_args() -> None:
    for name in FLAT_ARG_BUNDLES:
        bundle = REPO_ROOT / "experiments" / "variants" / name
        text = "\n".join(f.read_text() for f in [bundle / "prompts" / "system.md", *bundle.glob("skills/*/SKILL.md")])
        assert "args=[" not in text, f"{name}: a list-shaped args example is left"
        assert "args={" in text


# ---- issue_probe.py (v7): run the issue's own examples, show what they print, locate -------------------------------
ISSUE_EXPECTED = (
    "`pad` should upper-case its text.\n\n```python\nfrom pkg.padding import pad\nprint(pad('x').v)\n```\n\n"
    "Expected output:\n\n```\nX\n```\n")
ISSUE_RAISES = "Calling boom fails:\n\n```python\nfrom pkg.boom import boom\nboom(0)\n```\n"
ISSUE_PYCON = "In a shell:\n\n```pycon\n>>> from pkg.padding import pad\n>>> pad('x').v\n'x'\n```\nIt should be 'X'.\n"
ISSUE_NO_CODE = "The `pad` helper returns the text unchanged; it should upper-case it.\n\n```bash\npip install pkg\n```\n"
FIX = ("    return Padding(text)", "    return Padding(text.upper())")


def probe(path: Path, repo: Path, tmp: Path, *args: str, via_pwd: bool = True) -> subprocess.CompletedProcess:
    return run(path, repo, *args, via_pwd=via_pwd, tmp=tmp)


def marker(out: str, name: str = "ISSUE_PROBE") -> dict[str, int]:
    line = next(ln for ln in out.splitlines() if ln.startswith(name + " "))
    return {k: int(v) for k, v in (kv.split("=") for kv in line.split()[1:])}


def apply_fix(repo: Path) -> None:
    f = repo / "pkg" / "padding.py"
    f.write_text(f.read_text().replace(*FIX))


def git_status(repo: Path) -> str:
    return subprocess.run(["git", "status", "--porcelain"], cwd=repo, capture_output=True, text=True).stdout


@pytest.mark.parametrize("path", script("issue_probe.py"), ids=ids(script("issue_probe.py")))
@pytest.mark.parametrize("via_pwd", [False, True])
def test_issue_probe_runs_the_example_and_compares_with_the_expected_output(path, repo, tmp_path, via_pwd) -> None:
    r = probe(path, repo, tmp_path, "--issue", ISSUE_EXPECTED, via_pwd=via_pwd)
    assert r.returncode == 0, r.stderr
    m = marker(r.stdout)
    assert m["examples"] == 1 and m["ran"] == 1 and m["bug_shown"] == 1
    assert "DIFFERS from the expected output" in r.stdout and "got: x" in r.stdout
    assert "pkg/padding.py:12-13" in r.stdout and "def pad(text)" in r.stdout      # LOCATE: names used by the example
    assert "MEMO:" in r.stdout and "NEXT:" in r.stdout
    assert git_status(repo) == ""                                                  # state lives in .git, not the patch
    assert (repo / ".git" / "v7_probe" / "state.json").is_file()


@pytest.mark.parametrize("path", script("issue_probe.py"), ids=ids(script("issue_probe.py")))
def test_issue_probe_after_an_edit_reruns_every_experiment(path, repo, tmp_path) -> None:
    probe(path, repo, tmp_path, "--issue", ISSUE_EXPECTED)
    unchanged = probe(path, repo, tmp_path, "--after", "yes")
    assert marker(unchanged.stdout, "ISSUE_PROBE_AFTER") == {"changed": 0, "now_expected": 0, "experiments": 1}
    apply_fix(repo)
    after = probe(path, repo, tmp_path, "--after", "yes")
    assert marker(after.stdout, "ISSUE_PROBE_AFTER") == {"changed": 1, "now_expected": 1, "experiments": 1}
    assert "now MATCHES the expected output" in after.stdout


@pytest.mark.parametrize("path", script("issue_probe.py"), ids=ids(script("issue_probe.py")))
def test_issue_probe_turns_traceback_frames_into_locations(path, repo, tmp_path) -> None:
    (repo / "pkg" / "boom.py").write_text("def boom(x):\n    return 1 / x\n")
    r = probe(path, repo, tmp_path, "--issue", ISSUE_RAISES)
    m = marker(r.stdout)
    assert m["bug_shown"] == 1 and m["frames"] >= 1
    assert "ZeroDivisionError" in r.stdout and "pkg/boom.py:2 in boom" in r.stdout


@pytest.mark.parametrize("path", script("issue_probe.py"), ids=ids(script("issue_probe.py")))
def test_issue_probe_replays_an_interactive_session(path, repo, tmp_path) -> None:
    r = probe(path, repo, tmp_path, "--issue", ISSUE_PYCON)
    assert marker(r.stdout)["ran"] == 1 and "'x'" in r.stdout


@pytest.mark.parametrize("path", script("issue_probe.py"), ids=ids(script("issue_probe.py")))
def test_issue_probe_without_an_example_still_locates_and_offers_one_experiment(path, repo, tmp_path) -> None:
    r = probe(path, repo, tmp_path, "--issue", ISSUE_NO_CODE)
    assert marker(r.stdout)["examples"] == 0
    assert "No runnable Python example" in r.stdout and "\"code\"" in r.stdout      # bash block ignored
    assert "def pad(text)" in r.stdout                                               # LOCATE from `pad`
    mine = probe(path, repo, tmp_path, "--code", "from pkg.padding import pad\nprint(pad('x').v)")
    assert "x" in mine.stdout and marker(mine.stdout)["ran"] == 1
    apply_fix(repo)
    after = probe(path, repo, tmp_path, "--after", "yes")
    assert marker(after.stdout, "ISSUE_PROBE_AFTER")["changed"] == 1


@pytest.mark.parametrize("path", script("issue_probe.py"), ids=ids(script("issue_probe.py")))
def test_issue_probe_bounds_time_and_output(path, repo, tmp_path) -> None:
    slow = "```python\nimport time\ntime.sleep(30)\n```\n"
    r = probe(path, repo, tmp_path, "--issue", slow, "--timeout", "2")
    assert "TIMEOUT" in r.stdout and marker(r.stdout)["ran"] == 1
    loud = "```python\nfor i in range(20000):\n    print('line', i)\n```\n"
    r = probe(path, repo, tmp_path, "--issue", loud)
    assert len(r.stdout) <= 3600


@pytest.mark.parametrize("path", script("issue_probe.py"), ids=ids(script("issue_probe.py")))
def test_issue_probe_needs_an_issue_first(path, repo, tmp_path) -> None:
    r = probe(path, repo, tmp_path, "--after", "yes")
    assert r.returncode == 0 and "\"issue\"" in r.stdout       # tells the model what to call first


@pytest.mark.parametrize("path", script("issue_probe.py"), ids=ids(script("issue_probe.py")))
def test_issue_probe_does_not_call_a_missing_package_the_bug(path, repo, tmp_path) -> None:
    env_issue = "```python\nimport some_missing_pkg_xyz\nprint(1)\n```\n"
    r = probe(path, repo, tmp_path, "--issue", env_issue)
    assert marker(r.stdout)["bug_shown"] == 0 and "not installed here" in r.stdout
    own = "```python\nfrom pkg.nothing_here import f\n```\n"             # a repo module that does not exist: real error
    assert marker(probe(path, repo, tmp_path, "--issue", own).stdout)["bug_shown"] == 1


@pytest.mark.parametrize("path", script("issue_probe.py"), ids=ids(script("issue_probe.py")))
def test_issue_probe_treats_a_fragment_as_incomplete_not_as_the_bug(path, repo, tmp_path) -> None:
    fragment = "```python\nclass Item(BaseModel):\n    x: int\n\nprint(Item(x=1))\n```\n"   # BaseModel never imported
    r = probe(path, repo, tmp_path, "--issue", fragment)
    assert marker(r.stdout)["bug_shown"] == 0 and "INCOMPLETE" in r.stdout


@pytest.mark.parametrize("path", script("issue_probe.py"), ids=ids(script("issue_probe.py")))
def test_issue_probe_locate_prefers_specific_source_definitions(path, repo, tmp_path) -> None:
    (repo / "docs_src").mkdir()
    (repo / "docs_src" / "tutorial.py").write_text("def pad(text):\n    return text\n")      # a docs copy
    (repo / "pkg" / "big.py").write_text("def get():\n    pass\n")                           # generic name
    issue = "`pad` and `get` misbehave.\n\n```python\nfrom pkg.padding import pad\nprint(pad('x').v)\n```\n"
    out = probe(path, repo, tmp_path, "--issue", issue).stdout
    locate = out.split("LOCATE", 1)[1]
    assert "pkg/padding.py:12-13" in locate and "docs_src" not in locate and "pkg/big.py" not in locate
    assert "NEXT: read_file pkg/padding.py start_line=12" in out


@pytest.mark.parametrize("path", script("issue_probe.py"), ids=ids(script("issue_probe.py")))
def test_issue_probe_runs_a_copied_example_with_its_expected_output(path, repo, tmp_path) -> None:
    """The first call in v7 passes the issue's code (short, copyable), not the whole statement."""
    r = probe(path, repo, tmp_path, "--code", "from pkg.padding import pad\nprint(pad('x').v)", "--expected", "X")
    m = marker(r.stdout)
    assert m["ran"] == 1 and m["bug_shown"] == 1 and "DIFFERS from the expected output" in r.stdout
    assert "pkg/padding.py:12-13" in r.stdout and "NEXT: read_file pkg/padding.py" in r.stdout     # LOCATE too
    apply_fix(repo)
    after = probe(path, repo, tmp_path, "--after", "yes")
    assert marker(after.stdout, "ISSUE_PROBE_AFTER")["now_expected"] == 1


@pytest.mark.parametrize("path", script("issue_probe.py"), ids=ids(script("issue_probe.py")))
def test_issue_probe_examples_get_no_keyboard_input(path, repo, tmp_path) -> None:
    import time
    t0 = time.time()
    r = probe(path, repo, tmp_path, "--code", "name = input('your name: ')\nprint(name)", "--timeout", "10")
    assert time.time() - t0 < 8 and "TIMEOUT" not in r.stdout and "EOFError" in r.stdout


FILE_ARG = [p for p in script("issue_probe.py") if p.parents[3].name not in ("v7",)]      # v7b onwards


@pytest.mark.parametrize("path", FILE_ARG, ids=ids(FILE_ARG))
def test_issue_probe_reads_the_example_from_a_file(path, repo, tmp_path) -> None:
    """v7b: the model writes the example with run_command (a flat string) and passes only its short path."""
    example = tmp_path / "issue_example.py"
    example.write_text("from pkg.padding import pad\nprint(pad('x').v)\n")
    r = probe(path, repo, tmp_path, "--file", str(example), "--expected", "X")
    assert marker(r.stdout)["bug_shown"] == 1 and "DIFFERS from the expected output" in r.stdout
    missing = probe(path, repo, tmp_path, "--file", str(tmp_path / "nope.py"))
    assert "not found" in missing.stdout and missing.returncode == 0
