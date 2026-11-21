"""Review the patch before submit_patch: what changed, and anything that would break or weaken it.

Everything in the repo's working tree goes into the patch, including untracked files. This flags:
  UNTRACKED      new files (scratch scripts, core dumps, outputs): delete them unless the task needs a new file
  BINARY         binary files (a core dump can make the patch fail to apply)
  TEST FILE      edits to tests: grading discards them, so the fix must not depend on them
  RUNNER CONFIG  conftest.py / pytest.ini / tox.ini / setup.cfg / pyproject.toml must not change
  SYNTAX         a changed .py file that does not compile
  EMPTY          nothing changed
  LARGE          a very large diff (usually reformatting or a stray file)
It only reads: nothing is written into the repo.

Usage (from the agent): run_skill_script(skill_name="step4-select-best-candidate-and-submit", file_path="scripts/check_patch.py")
The repo is found from --repo, else $PWD, else /workspace.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

EXECUTOR_TEMP_PREFIX = ".adk_exec_"         # the skill-script runner's own temp file, removed after the call
RUNNER_CONFIG = {"conftest.py", "pytest.ini", "tox.ini", "setup.cfg", "pyproject.toml"}
TEST_DIRS = {"tests", "test", "testing"}
LARGE_LINES = 500
BINARY_SNIFF = 8192


def find_repo(arg: str | None) -> Path:
    for cand in (arg, os.environ.get("PWD"), "/workspace", os.getcwd()):
        if cand and (Path(cand) / ".git").exists():
            return Path(cand)
    if arg:
        return Path(arg)
    sys.exit("repo not found: pass --repo /path/to/repo")


def git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True).stdout


def is_test(path: str) -> bool:
    name = Path(path).name
    return bool(TEST_DIRS & set(path.split("/")[:-1])) or name.startswith("test_") or name.endswith("_test.py")


def looks_binary(path: Path) -> bool:
    try:
        return b"\x00" in path.read_bytes()[:BINARY_SNIFF]
    except OSError:
        return False


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--repo")
    args = ap.parse_args()
    repo = find_repo(args.repo)

    tracked: dict[str, tuple[str, str]] = {}               # path -> (added, deleted); "-" for binary
    for line in git(repo, "diff", "--numstat", "HEAD").splitlines():
        parts = line.split("\t")
        if len(parts) == 3:
            tracked[parts[2]] = (parts[0], parts[1])
    untracked = [p for p in git(repo, "ls-files", "--others", "--exclude-standard").splitlines()
                 if not Path(p).name.startswith(EXECUTOR_TEMP_PREFIX)]

    problems: list[str] = []
    print("Changed files:")
    for path, (add, rem) in tracked.items():
        print(f"  {path}  (+{add} -{rem})")
    for path in untracked:
        print(f"  {path}  (new, untracked)")
    if not tracked and not untracked:
        problems.append("EMPTY: nothing changed. Make the edit before submitting.")

    for path in untracked:
        kind = "binary " if looks_binary(repo / path) else ""
        problems.append(f"UNTRACKED: {path} is a new {kind}file and will be in the patch. "
                        f"Delete it (rm {path}) unless the task needs this new file.")
    for path, (add, rem) in tracked.items():
        if add == "-" and rem == "-":
            problems.append(f"BINARY: {path} changed as a binary file. Restore it: git checkout -- {path}")
    for path in [*tracked, *untracked]:
        if Path(path).name in RUNNER_CONFIG:
            problems.append(f"RUNNER CONFIG: {path} must not change. Restore it: git checkout -- {path}")
        elif is_test(path):
            problems.append(f"TEST FILE: {path} is a test file; grading discards edits to tests, so your fix must "
                            f"work without them. Revert: git checkout -- {path} (or rm it if new).")
    for path in [*tracked, *untracked]:
        full = repo / path
        if path.endswith(".py") and full.is_file() and not looks_binary(full):
            try:
                compile(full.read_text(errors="replace"), path, "exec")
            except SyntaxError as e:
                problems.append(f"SYNTAX: {path} line {e.lineno}: {e.msg}. Fix it before submitting.")
    total = sum(int(a) + int(r) for a, r in tracked.values() if a.isdigit() and r.isdigit())
    if total > LARGE_LINES:
        problems.append(f"LARGE: {total} changed lines. Check for reformatting or files you did not mean to change.")

    print()
    if problems:
        for p in problems:
            print(f"- {p}")
        print(f"\nFIX BEFORE SUBMIT: {len(problems)} problem(s). Then run this check again, or submit_patch if "
              "you are out of time.")
    else:
        print("OK: ready to submit_patch.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
