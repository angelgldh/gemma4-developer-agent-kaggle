"""Run the reproduction test and decide whether it reproduces the issue (before the edit) or shows it fixed (after).

before: the test must FAIL with an AssertionError on the unchanged code (FAILS_AS_EXPECTED). A test that already
        passes (PASSES_ALREADY), crashes on setup (TEST_ERROR) or hangs (TIMEOUT) does not reproduce the issue.
        After 2 such attempts the script prints decision=NO_REPRO: stop writing tests and follow the NO_REPRO rule.
after:  the same test must now PASS (FIXED); otherwise STILL_FAILS or TEST_ERROR.
The first stdout line is a marker:  REPRO_GATE phase=<before|after> status=<STATUS> attempt=<N> [decision=NO_REPRO]

Usage (from the agent): run_skill_script(skill_name="step1-reproduce-issue-with-failing-test",
                                         file_path="scripts/repro_gate.py", args=["before"])   # or ["after"]
The test lives at /tmp/repro_test.py. The repo is found from --repo, else $PWD, else /workspace.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

MAX_BAD_ATTEMPTS = 2
TAIL_LINES = 25


def find_repo(arg: str | None) -> Path:
    for cand in (arg, os.environ.get("PWD"), "/workspace", os.getcwd()):
        if cand and (Path(cand) / ".git").exists():
            return Path(cand)
    if arg:
        return Path(arg)
    sys.exit("repo not found: pass --repo /path/to/repo")


def recover_misplaced(test: Path, repo: Path) -> str:
    """write_file('/tmp/repro_test.py') lands in <repo>/tmp/repro_test.py: move it to /tmp (and out of the patch)."""
    stray = repo / "tmp" / test.name
    if stray.is_file() and stray.read_text().strip() and not (test.is_file() and test.read_text().strip()):
        test.write_text(stray.read_text())
        stray.unlink()
        if not any(stray.parent.iterdir()):
            stray.parent.rmdir()
        return f"(moved {stray} to {test}: file tools write inside the repo; use run_command with a heredoc for /tmp)"
    return ""


def run_test(test: Path, repo: Path, timeout: int) -> tuple[str, str]:
    """(outcome, output): outcome is PASS, ASSERT, ERROR, TIMEOUT or MISSING (absent, empty or without assert)."""
    if not test.is_file() or "assert" not in test.read_text():
        return "MISSING", (f"{test} is missing, empty or has no assert: write the test first with run_command "
                           f"(cat > {test} << 'EOF' ... EOF); it must assert the behaviour the task asks for")
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1",
               PYTHONPATH=os.pathsep.join(p for p in (str(repo), str(repo / "src"), os.environ.get("PYTHONPATH")) if p))
    try:
        r = subprocess.run([sys.executable, str(test)], cwd=repo, env=env, capture_output=True, text=True,
                           timeout=timeout)
    except subprocess.TimeoutExpired:
        return "TIMEOUT", f"the test ran longer than {timeout} s"
    out = (r.stdout + r.stderr).strip()
    if r.returncode == 0:
        return "PASS", out
    last = next((ln for ln in reversed(out.splitlines()) if ln.strip()), "")
    return ("ASSERT" if last.startswith("AssertionError") or "AssertionError" in last else "ERROR"), out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("phase", choices=["before", "after"])
    ap.add_argument("--repo")
    ap.add_argument("--test", default="/tmp/repro_test.py")
    ap.add_argument("--state", default="/tmp/repro_state.json")
    ap.add_argument("--timeout", type=int, default=60)
    args = ap.parse_args()
    repo, test, state_path = find_repo(args.repo), Path(args.test), Path(args.state)
    state = json.loads(state_path.read_text()) if state_path.exists() else {"bad_attempts": 0, "reproduced": False}

    moved = recover_misplaced(test, repo)
    outcome, out = run_test(test, repo, args.timeout)
    out = f"{moved}\n{out}".strip() if moved else out
    extra = ""
    if args.phase == "before":
        status = {"ASSERT": "FAILS_AS_EXPECTED", "PASS": "PASSES_ALREADY", "ERROR": "TEST_ERROR",
                  "TIMEOUT": "TIMEOUT", "MISSING": "TEST_MISSING"}[outcome]
        if status == "FAILS_AS_EXPECTED":
            state["reproduced"] = True
            advice = "Reproduced. Keep this test unchanged; it is your acceptance test for the fix."
        else:
            state["bad_attempts"] += 1
            advice = {"PASSES_ALREADY": "The test passes on unchanged code: it does not capture the bug. Assert the "
                                        "behaviour the task asks for, which the current code gets wrong.",
                      "TEST_ERROR": "The test crashed before its assertion (import or setup error). Fix the test, "
                                    "not the code; use the exact import paths of the repository.",
                      "TIMEOUT": "The test hangs: make it smaller.",
                      "TEST_MISSING": "Write the test first: it must contain assert statements."}[status]
        if not state["reproduced"] and state["bad_attempts"] >= MAX_BAD_ATTEMPTS:
            extra = " decision=NO_REPRO"
            advice = "NO_REPRO: stop writing tests now and follow the NO_REPRO rule of your instructions."
    else:
        status = {"PASS": "FIXED", "ASSERT": "STILL_FAILS", "ERROR": "TEST_ERROR", "TIMEOUT": "TIMEOUT",
                  "MISSING": "TEST_MISSING"}[outcome]
        extra = f" reproduced={'yes' if state['reproduced'] else 'no'}"
        advice = ("Fixed: the reproduction test passes now." if status == "FIXED" else
                  "Not fixed yet: read the output below and correct the change (at most 2 repair rounds).")
    attempt = state["bad_attempts"] + (1 if state["reproduced"] else 0)
    state_path.write_text(json.dumps(state))
    print(f"REPRO_GATE phase={args.phase} status={status} attempt={attempt}{extra}")
    print(advice)
    if out:
        print("--- test output (last lines) ---")
        print("\n".join(out.splitlines()[-TAIL_LINES:]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
