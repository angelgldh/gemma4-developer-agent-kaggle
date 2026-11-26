"""Spec for `skills/fix-loop/scripts/fixloop.py` (ladder session 3: s3r1, s3r2, s3r3).

The script does the bookkeeping steps of a fix for the model: `start <symbol>` (grep, closest test, history, notes),
`repro` (CASE lines from /tmp/cases.py, before/after once edited) and `verify [test]` (syntax, cases, pytest, NEW vs
PRE-EXISTING, notes). Three rung flags switch on the clock (CLOCK), the computed NEXT line (NEXT_RULES) and failure
hints (PLAYBOOK); the copies must differ only in that block. Each test runs every copy on a synthetic git repo, with
$FIXLOOP_TMP standing in for /tmp and $FIXLOOP_NOW as a fake clock.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from common.constants import REPO_ROOT

COPIES = sorted((REPO_ROOT / "experiments" / "variants").glob("*/skills/fix-loop/scripts/fixloop.py"))
FLAG_BLOCK = re.compile(r"# ---- rung flags.*?# ---- end of rung flags ----\n", re.S)

BUGGY = 'def parse_size(s):\n    if not s:\n        raise ValueError("")\n    return int(s)\n'
FIXED = 'def parse_size(s):\n    if not s:\n        return 0\n    return int(s)\n'
BROKEN = 'def parse_size(s):\n    if not s:\n        return 0\n    return int(s) + 1\n'
CASES = 'from pkg.size import parse_size\ncase("empty", lambda: parse_size(""), 0)\ncase("five", lambda: parse_size("5"), 5)\n'


def ids(paths: list[Path]) -> list[str]:
    return [p.parts[-5] for p in paths]


def flags(path: Path) -> dict[str, bool]:
    block = FLAG_BLOCK.search(path.read_text()).group(0)
    return {k: v == "True" for k, v in re.findall(r"^(\w+) = (True|False)", block, re.M)}


def git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=repo, check=True,
                          capture_output=True, text=True).stdout


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    r = tmp_path / "repo"
    (r / "pkg").mkdir(parents=True)
    (r / "tests").mkdir()
    (r / "pkg" / "__init__.py").write_text("")
    (r / "pkg" / "size.py").write_text(BUGGY.replace('raise ValueError("")', 'raise ValueError("bad")'))
    (r / "tests" / "test_size.py").write_text(
        "from pkg.size import parse_size\n\n\ndef test_int():\n    assert parse_size('5') == 5\n")
    (r / "tests" / "test_broken.py").write_text(
        "from pkg.size import parse_size\n\n\ndef test_int():\n    assert parse_size('5') == 5\n\n\n"
        "def test_old():\n    assert 1 == 2\n")
    git(r, "init", "-q")
    git(r, "add", "-A")
    git(r, "commit", "-qm", "base")
    (r / "pkg" / "size.py").write_text(BUGGY)
    git(r, "commit", "-qam", "Use an empty message for empty sizes")
    return r


class Loop:
    """Runs one copy of fixloop.py like the sandbox does (or with --repo), with a fake /tmp and a fake clock."""

    def __init__(self, path: Path, repo: Path, tmp: Path, via_pwd: bool = False) -> None:
        self.path, self.repo, self.tmp, self.via_pwd = path, repo, tmp / "fake_tmp", via_pwd
        self.tmp.mkdir(exist_ok=True)
        self.clock = 1000.0
        self.tmp_var = "FIXLOOP_TMP"

    def __call__(self, *args: str, at: float | None = None) -> str:
        if at is not None:
            self.clock = 1000.0 + at
        env = {k: v for k, v in os.environ.items() if k not in ("PWD", "TMPDIR", "TEST_TMPDIR")}
        env.update({self.tmp_var: str(self.tmp)}, FIXLOOP_NOW=str(self.clock))
        if self.via_pwd:
            env["PWD"], cmd, cwd = str(self.repo), [sys.executable, str(self.path), *args], self.tmp
        else:
            cmd, cwd = [sys.executable, str(self.path), "--repo", str(self.repo), *args], self.repo.parent
        p = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, timeout=120)
        assert p.returncode == 0, p.stderr
        return p.stdout

    def cases(self, text: str = CASES) -> None:
        (self.tmp / "cases.py").write_text(text)

    def edit(self, text: str) -> None:
        (self.repo / "pkg" / "size.py").write_text(text)

    @property
    def notes(self) -> str:
        return (self.tmp / "notes.md").read_text()


def summary(out: str) -> str:
    """The first line that is not the clock line."""
    return next(line for line in out.splitlines() if not line.startswith("ELAPSED"))


def assert_clean(repo: Path, edited: bool) -> None:
    status = git(repo, "status", "--porcelain", "--untracked-files=all")
    assert status == (" M pkg/size.py\n" if edited else ""), status
    assert git(repo, "stash", "list") == ""


# ---- copies --------------------------------------------------------------------------------------------------------
def test_copies_exist_and_differ_only_in_the_flag_block() -> None:
    assert {ids([c])[0] for c in COPIES} >= {"s3r1", "s3r2", "s3r3"}
    bodies = {FLAG_BLOCK.sub("", c.read_text()) for c in COPIES}
    assert len(bodies) == 1, "fixloop copies must differ only in the rung flags"
    assert flags(COPIES[0]).keys() == {"CLOCK", "NEXT_RULES", "PLAYBOOK"}


def test_rung_flags_match_the_ladder() -> None:
    by = {ids([c])[0]: flags(c) for c in COPIES}
    assert by["s3r1"] == {"CLOCK": False, "NEXT_RULES": False, "PLAYBOOK": False}
    assert by["s3r2"] == {"CLOCK": True, "NEXT_RULES": True, "PLAYBOOK": False}
    assert by["s3r3"] == {"CLOCK": True, "NEXT_RULES": True, "PLAYBOOK": True}


# ---- start ---------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("path", COPIES, ids=ids(COPIES))
@pytest.mark.parametrize("via_pwd", [False, True])
def test_start_locates_the_symbol_its_test_and_history(path: Path, repo: Path, tmp_path: Path, via_pwd: bool) -> None:
    loop = Loop(path, repo, tmp_path, via_pwd)
    out = loop("start", "parse_size")
    assert summary(out).startswith("START 'parse_size': 1 source hits in 1 files")
    assert "pkg/size.py:1:def parse_size" in out
    assert "CLOSEST TEST: tests/test_size.py" in out
    assert "HISTORY of pkg/size.py" in out and "Use an empty message for empty sizes" in out
    assert "LOCATION: pkg/size.py | TEST: tests/test_size.py" in loop.notes
    assert_clean(repo, edited=False)


@pytest.mark.parametrize("path", COPIES, ids=ids(COPIES))
def test_start_without_hits_or_symbol(path: Path, repo: Path, tmp_path: Path) -> None:
    loop = Loop(path, repo, tmp_path)
    assert "GREP: no hits" in loop("start", "no_such_name_anywhere")
    assert "give the most specific name" in loop("start")


# ---- repro ---------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("path", COPIES, ids=ids(COPIES))
def test_repro_shows_the_bug_with_the_empty_exception_message(path: Path, repo: Path, tmp_path: Path) -> None:
    loop = Loop(path, repo, tmp_path)
    loop.cases()
    out = loop("repro")
    assert summary(out) == "REPRO on the current code: 1/2 PASS, 1 FAIL"
    assert "CASE empty: expected 0, got ValueError('') at pkg/size.py:3 -> FAIL" in out
    assert "CASE five: expected 5, got 5 -> PASS" in out
    assert "REPRO: 1/2 PASS on the current code" in loop.notes
    assert_clean(repo, edited=False)


@pytest.mark.parametrize("path", COPIES, ids=ids(COPIES))
def test_repro_after_an_edit_shows_before_and_now(path: Path, repo: Path, tmp_path: Path) -> None:
    loop = Loop(path, repo, tmp_path)
    loop.cases()
    loop.edit(FIXED)
    out = loop("repro")
    assert summary(out) == "REPRO after your edit: 2/2 PASS, 0 FAIL (original code: 1 FAIL)"
    assert "CASE empty: expected 0 | before ValueError('') at pkg/size.py:3 -> FAIL | now 0 -> PASS" in out
    assert (repo / "pkg" / "size.py").read_text() == FIXED                    # the edit is restored
    assert_clean(repo, edited=True)


@pytest.mark.parametrize("path", COPIES, ids=ids(COPIES))
def test_repro_reports_a_broken_cases_file_missing_file_and_input_wait(path: Path, repo: Path, tmp_path: Path) -> None:
    loop = Loop(path, repo, tmp_path)
    assert "/tmp/cases.py not found" in loop("repro")
    loop.cases("from pkg.size import nope\n")
    assert "CASES FILE ERROR: ImportError" in loop("repro")
    loop.cases('case("asks", lambda: input("? "), "x")\ncase("exc", lambda: int("x"), ValueError)\n')
    out = loop("repro")
    assert "CASE asks: expected 'x', got EOFError" in out and "-> FAIL" in out       # no stdin: no hang
    assert "CASE exc: expected ValueError, got ValueError(" in out and "-> PASS" in out


@pytest.mark.parametrize("path", COPIES, ids=ids(COPIES))
def test_output_is_summary_first_and_under_the_harness_cut(path: Path, repo: Path, tmp_path: Path) -> None:
    loop = Loop(path, repo, tmp_path)
    loop.cases("from pkg.size import parse_size\n" + "".join(
        f'case("c{i} {"x" * 60}", lambda: parse_size(""), {i})\n' for i in range(200)))
    out = loop("repro")
    assert summary(out).startswith("REPRO on the current code: 0/200 PASS")
    assert len(out) < 5000


# ---- verify --------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("path", COPIES, ids=ids(COPIES))
def test_verify_catches_a_syntax_error_before_pytest(path: Path, repo: Path, tmp_path: Path) -> None:
    loop = Loop(path, repo, tmp_path)
    loop.edit("def parse_size(s:\n    return 0\n")
    out = loop("verify", "tests/test_size.py")
    assert summary(out).startswith("VERIFY #1: SYNTAX ERROR in pkg/size.py:1")
    assert "PYTEST_EXIT" not in out


@pytest.mark.parametrize("path", COPIES, ids=ids(COPIES))
def test_verify_labels_new_and_pre_existing_failures(path: Path, repo: Path, tmp_path: Path) -> None:
    loop = Loop(path, repo, tmp_path)
    loop.cases()
    loop.edit(BROKEN)
    out = loop("verify", "tests/test_broken.py")
    assert summary(out) == "VERIFY #1: SYNTAX ok, CASES 1/2 PASS, PYTEST_EXIT=1 (failures) (1 NEW, 1 PRE-EXISTING)"
    assert "NEW failures (yours, not on the original code):\ntests/test_broken.py::test_int" in out
    assert "PRE-EXISTING failures" in out and "tests/test_broken.py::test_old" in out
    assert "assert 6 == 5" in out                                              # the first NEW failure's traceback
    assert "VERIFY #1: CASES 1/2, PYTEST_EXIT=1, NEW 1, PRE 1" in out           # notes printed
    assert_clean(repo, edited=True)


@pytest.mark.parametrize("path", COPIES, ids=ids(COPIES))
def test_verify_passes_with_only_pre_existing_failures(path: Path, repo: Path, tmp_path: Path) -> None:
    loop = Loop(path, repo, tmp_path)
    loop.cases()
    loop.edit(FIXED)
    out = loop("verify", "tests/test_broken.py")
    assert "CASES 2/2 PASS, PYTEST_EXIT=1 (failures) (0 NEW, 1 PRE-EXISTING)" in out
    assert "first failure" not in out                                          # no traceback for someone else's failure
    if flags(path)["NEXT_RULES"]:
        assert "NEXT: run git status --short" in out and "submit_patch" in out
    assert_clean(repo, edited=True)


@pytest.mark.parametrize("path", COPIES, ids=ids(COPIES))
def test_verify_uses_the_test_file_start_found(path: Path, repo: Path, tmp_path: Path) -> None:
    loop = Loop(path, repo, tmp_path)
    loop("start", "parse_size")
    loop.edit(FIXED)
    out = loop("verify")
    assert "PYTEST_EXIT=0 (pass)" in out and "CASES 0/0 PASS" in out


@pytest.mark.parametrize("path", COPIES, ids=ids(COPIES))
def test_verify_reports_a_test_that_could_not_run(path: Path, repo: Path, tmp_path: Path) -> None:
    loop = Loop(path, repo, tmp_path)
    loop.edit(FIXED)
    out = loop("verify", "tests/test_missing.py")
    assert "PYTEST_EXIT=4 (could not run)" in out


# ---- rung flags: clock, NEXT rules, playbook -------------------------------------------------------------------------
@pytest.mark.parametrize("path", COPIES, ids=ids(COPIES))
def test_clock_line_only_with_the_clock_flag(path: Path, repo: Path, tmp_path: Path) -> None:
    loop = Loop(path, repo, tmp_path)
    first = loop("start", "parse_size", at=0)
    later = loop("start", "parse_size", at=190)
    if flags(path)["CLOCK"]:
        assert first.startswith("ELAPSED 0m00s | SCRIPT CALLS 1\n")
        assert later.startswith("ELAPSED 3m10s | SCRIPT CALLS 2\n")
    else:
        assert "ELAPSED" not in first + later


def next_line(out: str) -> str:
    lines = [ln for ln in out.splitlines() if ln.startswith("NEXT: ")]
    assert len(lines) == 1 and out.rstrip().endswith(lines[0]), out
    return lines[0]


NEXT_COPIES = [c for c in COPIES if flags(c)["NEXT_RULES"]]
PLAIN_COPIES = [c for c in COPIES if not flags(c)["NEXT_RULES"]]


@pytest.mark.parametrize("path", PLAIN_COPIES, ids=ids(PLAIN_COPIES))
def test_no_next_line_without_the_flag(path: Path, repo: Path, tmp_path: Path) -> None:
    loop = Loop(path, repo, tmp_path)
    loop.cases()
    outs = [loop("start", "parse_size"), loop("repro")]
    loop.edit(BROKEN)
    outs.append(loop("verify", "tests/test_size.py"))
    assert not any("NEXT:" in o for o in outs)


@pytest.mark.parametrize("path", NEXT_COPIES, ids=ids(NEXT_COPIES))
def test_next_after_start_and_repro(path: Path, repo: Path, tmp_path: Path) -> None:
    loop = Loop(path, repo, tmp_path)
    assert "read pkg/size.py around line 1 and tests/test_size.py" in next_line(loop("start", "parse_size", at=0))
    loop.cases()
    assert "the bug is shown" in next_line(loop("repro", at=30))
    loop.edit(FIXED)
    assert "all cases pass: run verify" in next_line(loop("repro", at=60))


@pytest.mark.parametrize("path", NEXT_COPIES, ids=ids(NEXT_COPIES))
def test_next_low_promise_when_no_case_ever_fails(path: Path, repo: Path, tmp_path: Path) -> None:
    loop = Loop(path, repo, tmp_path)
    loop.cases('from pkg.size import parse_size\ncase("five", lambda: parse_size("5"), 5)\n')
    assert "no case shows the bug: add one case" in next_line(loop("repro", at=0))
    assert "low promise" in next_line(loop("repro", at=300))
    loop.edit(BROKEN)
    assert "low promise" in next_line(loop("verify", "tests/test_size.py", at=320))


@pytest.mark.parametrize("path", NEXT_COPIES, ids=ids(NEXT_COPIES))
def test_next_repair_rounds_then_stop(path: Path, repo: Path, tmp_path: Path) -> None:
    loop = Loop(path, repo, tmp_path)
    loop.cases()
    loop("repro", at=0)                                                         # the bug is shown
    loop.edit(BROKEN)
    assert "fix the NEW failure shown above" in next_line(loop("verify", "tests/test_size.py", at=60))
    assert "(repair 2 of 2)" in next_line(loop("verify", "tests/test_size.py", at=120))
    assert "stop repairing" in next_line(loop("verify", "tests/test_size.py", at=180))


@pytest.mark.parametrize("path", NEXT_COPIES, ids=ids(NEXT_COPIES))
def test_next_stops_repairing_after_the_soft_limit(path: Path, repo: Path, tmp_path: Path) -> None:
    loop = Loop(path, repo, tmp_path)
    loop.cases()
    loop("repro", at=0)
    loop.edit(BROKEN)
    assert "stop repairing" in next_line(loop("verify", "tests/test_size.py", at=430))


@pytest.mark.parametrize("path", NEXT_COPIES, ids=ids(NEXT_COPIES))
def test_next_submit_when_everything_passes(path: Path, repo: Path, tmp_path: Path) -> None:
    loop = Loop(path, repo, tmp_path)
    loop.cases()
    loop.edit(FIXED)
    assert "call submit_patch" in next_line(loop("verify", "tests/test_size.py", at=500))   # even late


@pytest.mark.parametrize("path", COPIES, ids=ids(COPIES))
def test_playbook_line_only_with_the_flag(path: Path, repo: Path, tmp_path: Path) -> None:
    loop = Loop(path, repo, tmp_path)
    loop.cases()
    loop.edit(BROKEN)
    broke = loop("verify", "tests/test_size.py")
    loop.edit("def parse_size(s):\n    return missing_name\n")
    name = loop("verify", "tests/test_size.py")
    if flags(path)["PLAYBOOK"]:
        assert "PLAYBOOK: you changed existing behaviour" in broke
        assert "PLAYBOOK: a name is missing" in name
    else:
        assert "PLAYBOOK" not in broke + name


@pytest.mark.parametrize("path", COPIES, ids=ids(COPIES))
@pytest.mark.parametrize("var", ["TEST_TMPDIR", "TMPDIR"])
def test_finds_the_models_tmp_through_the_sandbox_env(path: Path, repo: Path, tmp_path: Path, var: str) -> None:
    """Kaggle's subprocess sandbox: the model's /tmp/cases.py lands in the task's tmp folder, named by TEST_TMPDIR."""
    loop = Loop(path, repo, tmp_path, via_pwd=True)
    loop.tmp_var = var
    loop.cases()
    assert "CASE empty: expected 0, got ValueError('')" in loop("repro")
    assert (loop.tmp / "fixloop" / "state.json").exists() and (loop.tmp / "notes.md").exists()


# ---- found by the L1 local run (E4B): wrong verify argument, no start call, clock from the agent start -----------
@pytest.mark.parametrize("path", COPIES, ids=ids(COPIES))
def test_verify_maps_a_source_file_to_its_closest_test(path: Path, repo: Path, tmp_path: Path) -> None:
    loop = Loop(path, repo, tmp_path)
    loop.edit(FIXED)
    out = loop("verify", "pkg/size.py")
    assert "(pkg/size.py is not a test file: running the closest test, tests/test_size.py)" in out
    assert "PYTEST_EXIT=0 (pass)" in out


@pytest.mark.parametrize("path", COPIES, ids=ids(COPIES))
def test_verify_without_start_or_argument_finds_the_test_of_the_changed_file(path: Path, repo: Path,
                                                                            tmp_path: Path) -> None:
    loop = Loop(path, repo, tmp_path)
    loop.edit(FIXED)
    assert "PYTEST_EXIT=0 (pass)" in loop("verify")


CLOCK_COPIES = [c for c in COPIES if flags(c)["CLOCK"]]


@pytest.mark.parametrize("path", CLOCK_COPIES, ids=ids(CLOCK_COPIES))
def test_clock_starts_at_the_harness_baseline_commit(path: Path, repo: Path, tmp_path: Path) -> None:
    env = {**os.environ, "GIT_COMMITTER_DATE": "@1000 +0000", "GIT_AUTHOR_DATE": "@1000 +0000"}
    for cmd in (["commit", "-q", "--allow-empty", "-m", "baseline"], ["tag", "-f", "_swegemma_baseline"]):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *cmd], cwd=repo, env=env, check=True)
    loop = Loop(path, repo, tmp_path, via_pwd=True)
    assert loop("start", "parse_size", at=100).startswith("ELAPSED 1m40s | SCRIPT CALLS 1\n")
