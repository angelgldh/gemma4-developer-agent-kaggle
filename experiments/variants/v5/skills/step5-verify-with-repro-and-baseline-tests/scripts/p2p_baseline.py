"""Pass-to-pass (P2P) baseline: the existing tests that pass BEFORE your edit must still pass AFTER it.

save <source file>: on the unchanged code, run the existing test files that exercise <source file> (up to 3 files that
                    import it, ranked like find_related_tests.py) and remember which tests pass. Do this before editing.
check:              rerun the same files and list tests that passed before and fail now (your regressions).
The first stdout line is a marker:  P2P_BASELINE saved=<N> files=<...>  |  P2P_CHECK new_failures=<K>
P2P_UNAVAILABLE (pytest is disabled in this environment) or P2P_TIMEOUT mean: rely on the repro test instead.

Usage (from the agent): run_skill_script(skill_name="step5-verify-with-repro-and-baseline-tests",
                                         file_path="scripts/p2p_baseline.py", args=["save", "path/to/file.py"])
                        ... edit ...  then args=["check"]
The repo is found from --repo, else $PWD, else /workspace. Nothing is written into the repo.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

MASKED_TEXT = "pytest is disabled"
P2P_MAX_FILES = 3
P2P_MIN_SCORE = 5                # 5 = the test file imports the module (find_related_tests scoring)
SHOW_MAX = 10


def find_repo(arg: str | None) -> Path:
    for cand in (arg, os.environ.get("PWD"), "/workspace", os.getcwd()):
        if cand and (Path(cand) / ".git").exists():
            return Path(cand)
    if arg:
        return Path(arg)
    sys.exit("repo not found: pass --repo /path/to/repo")


def related():
    """find_related_tests.py ships next to this script (same skill). No .pyc is written into the bundle."""
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location("find_related_tests", Path(__file__).resolve().parent / "find_related_tests.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def run_pytest(repo: Path, files: list[str], xml: Path, timeout: int) -> tuple[str, dict[str, str]]:
    """(status, {test id: passed|failed|skipped}); status OK, UNAVAILABLE or TIMEOUT."""
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1",
               PYTHONPATH=os.pathsep.join(p for p in (str(repo), str(repo / "src"), os.environ.get("PYTHONPATH")) if p))
    xml.unlink(missing_ok=True)
    try:
        r = subprocess.run([sys.executable, "-m", "pytest", *files, "-q", "-p", "no:cacheprovider", f"--junitxml={xml}"],
                           cwd=repo, env=env, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return "TIMEOUT", {}
    if MASKED_TEXT in (r.stdout + r.stderr) or not xml.exists():
        return "UNAVAILABLE", {}
    results: dict[str, str] = {}
    for case in ET.parse(xml).getroot().iter("testcase"):
        tid = f"{case.get('classname', '')}::{case.get('name', '')}"
        kinds = {child.tag for child in case}
        results[tid] = "failed" if kinds & {"failure", "error"} else "skipped" if "skipped" in kinds else "passed"
    return "OK", results


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("action", choices=["save", "check"])
    ap.add_argument("file", nargs="?", help="save: the source file you will edit")
    ap.add_argument("--repo")
    ap.add_argument("--state", default="/tmp/p2p_baseline.json")
    ap.add_argument("--timeout", type=int, default=90)
    args = ap.parse_args()
    repo, state_path = find_repo(args.repo), Path(args.state)
    xml = state_path.with_suffix(f".{args.action}.xml")

    if args.action == "save":
        if not args.file:
            print("P2P_BASELINE saved=0 files=none (give the source file you will edit)")
            return 0
        rel = args.file.removeprefix("./")
        mod = related()
        ranked = mod.rank(repo, rel) if (repo / rel).is_file() else []
        files = [t for pts, t, _ in ranked if pts >= P2P_MIN_SCORE][:P2P_MAX_FILES]
        if not files:
            state_path.write_text(json.dumps({"files": [], "passed": []}))
            print("P2P_BASELINE saved=0 files=none (no existing test exercises this file; rely on the repro test)")
            return 0
        status, results = run_pytest(repo, files, xml, args.timeout)
        if status != "OK":
            state_path.write_text(json.dumps({"files": files, "passed": [], "status": status}))
            print(f"P2P_{status} files={','.join(files)} (rely on the repro test instead)")
            return 0
        passed = sorted(t for t, r in results.items() if r == "passed")
        state_path.write_text(json.dumps({"files": files, "passed": passed}))
        print(f"P2P_BASELINE saved={len(passed)} files={','.join(files)}")
        print(f"{len(passed)} existing tests pass before your edit; they must still pass after it.")
        return 0

    state = json.loads(state_path.read_text()) if state_path.exists() else {}
    if not state.get("files"):
        print("P2P_CHECK new_failures=0 (no baseline: nothing to compare)")
        return 0
    status, results = run_pytest(repo, state["files"], xml, args.timeout)
    if status != "OK":
        print(f"P2P_{status} (rely on the repro test instead)")
        return 0
    broken = [t for t in state["passed"] if results.get(t) != "passed"]
    print(f"P2P_CHECK new_failures={len(broken)}")
    if broken:
        print("Tests that passed before your edit and fail now (fix your change, do not edit the tests):")
        for t in broken[:SHOW_MAX]:
            print(f"  {t}  ({results.get(t, 'not run: collection or import error')})")
    else:
        print("No regressions in the existing tests.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
