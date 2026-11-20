"""Try candidate fixes one by one, test each against the evidence, and apply the best one (K Prize-style selection).

Candidates are SEARCH/REPLACE files at /tmp/cand_<name>.sr, written by the fixers:
    FILE: path/to/file.py
    <<<<<<< SEARCH
    exact lines to replace
    =======
    new lines
    >>>>>>> REPLACE
(several blocks allowed, each with its own FILE line).

try <names...>: for each candidate, apply it to /workspace, run the reproduction test (/tmp/repro_test.py) and the
                existing-test baseline (/tmp/p2p_baseline.json), record the result, then reset /workspace to the
                baseline. One line per candidate:  CANDIDATE name=<n> applied=<yes|no> repro=<FIXED|STILL_FAILS|...|-> p2p_new=<K|->
pick:           apply the best tried candidate: applies > repro FIXED > fewest new failures > smallest diff.
                Prints  PICKED name=<n> reason=...   (PICKED name=none: no candidate applies; make the edit yourself.)
reset:          put /workspace back to the baseline.

Usage (from the agent): run_skill_script(skill_name="step4-select-best-candidate-and-submit",
                                         file_path="scripts/candidates.py", args=["try", "minimal", "broad"])
The repo is found from --repo, else $PWD, else /workspace. repro_gate.py and p2p_baseline.py ship next to it.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import subprocess
import sys
from pathlib import Path

BLOCK = re.compile(r"FILE:\s*(\S+)\s*\n<<<<<<< SEARCH\n(.*?)\n=======\n(.*?)\n>>>>>>> REPLACE", re.S)
BASE_TAG = "_swegemma_baseline"


def find_repo(arg: str | None) -> Path:
    for cand in (arg, os.environ.get("PWD"), "/workspace", os.getcwd()):
        if cand and (Path(cand) / ".git").exists():
            return Path(cand)
    if arg:
        return Path(arg)
    sys.exit("repo not found: pass --repo /path/to/repo")


def sibling(name: str):
    sys.dont_write_bytecode = True                     # never write .pyc into the bundle
    spec = importlib.util.spec_from_file_location(name, Path(__file__).resolve().parent / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True)


def base_ref(repo: Path) -> str:
    return BASE_TAG if git(repo, "rev-parse", "--verify", "-q", BASE_TAG).returncode == 0 else "HEAD"


def reset(repo: Path) -> None:
    git(repo, "checkout", "-q", base_ref(repo), "--", ".")
    git(repo, "clean", "-fdq")


def apply_sr(repo: Path, sr_text: str) -> tuple[bool, str]:
    blocks = BLOCK.findall(sr_text)
    if not blocks:
        return False, "no SEARCH/REPLACE block found"
    for rel, search, replace in blocks:
        path = repo / rel.removeprefix("/workspace/").removeprefix("./")
        if not path.is_file():
            return False, f"file not found: {rel}"
        text = path.read_text()
        count = text.count(search)
        if count == 0:                                  # tolerate trailing-whitespace differences only
            norm = lambda s: "\n".join(ln.rstrip() for ln in s.splitlines())  # noqa: E731
            if norm(text).count(norm(search)) == 1:
                text, search = norm(text) + ("\n" if text.endswith("\n") else ""), norm(search)
                count = 1
        if count != 1:
            return False, f"SEARCH text found {count} times in {rel} (must be exactly once)"
        path.write_text(text.replace(search, replace, 1))
    return True, f"{len(blocks)} block(s)"


def evaluate(repo: Path, tmp: Path, timeout: int) -> tuple[str, str]:
    gate, base = sibling("repro_gate"), sibling("p2p_baseline")
    test = tmp / "repro_test.py"
    repro = "-"
    if test.is_file():
        outcome, _ = gate.run_test(test, repo, timeout)
        repro = {"PASS": "FIXED", "ASSERT": "STILL_FAILS", "ERROR": "TEST_ERROR", "TIMEOUT": "TIMEOUT"}.get(outcome, "-")
    p2p_new = "-"
    state_path = tmp / "p2p_baseline.json"
    state = json.loads(state_path.read_text()) if state_path.exists() else {}
    if state.get("files"):
        status, results = base.run_pytest(repo, state["files"], tmp / "p2p_candidate.xml", timeout)
        if status == "OK":
            p2p_new = str(sum(results.get(t) != "passed" for t in state["passed"]))
    return repro, p2p_new


def diff_lines(repo: Path) -> int:
    out = git(repo, "diff", "--numstat", base_ref(repo)).stdout
    return sum(int(a) + int(b) for a, b, *_ in (ln.split("\t") for ln in out.splitlines()) if a.isdigit() and b.isdigit())


def rank_key(r: dict) -> tuple:
    p2p = int(r["p2p_new"]) if r["p2p_new"].isdigit() else 0.5      # unknown sits between 0 and 1 regressions
    return (r["applied"] != "yes", r["repro"] != "FIXED", p2p, r["diff_lines"])


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("action", choices=["try", "pick", "reset"])
    ap.add_argument("names", nargs="*")
    ap.add_argument("--repo")
    ap.add_argument("--tmp", default="/tmp")
    ap.add_argument("--timeout", type=int, default=60)
    args = ap.parse_args()
    repo, tmp = find_repo(args.repo), Path(args.tmp)
    results_path = tmp / "candidates.json"

    if args.action == "reset":
        reset(repo)
        print("RESET to baseline")
        return 0

    if args.action == "try":
        results = json.loads(results_path.read_text()) if results_path.exists() else {}
        for name in args.names or ["minimal", "broad"]:
            reset(repo)
            sr = tmp / f"cand_{name}.sr"
            if not sr.is_file():
                results[name] = {"applied": "no", "repro": "-", "p2p_new": "-", "diff_lines": 0, "why": "file missing"}
            else:
                ok, why = apply_sr(repo, sr.read_text())
                if ok:
                    repro, p2p_new = evaluate(repo, tmp, args.timeout)
                    results[name] = {"applied": "yes", "repro": repro, "p2p_new": p2p_new,
                                     "diff_lines": diff_lines(repo), "why": why}
                else:
                    results[name] = {"applied": "no", "repro": "-", "p2p_new": "-", "diff_lines": 0, "why": why}
            r = results[name]
            print(f"CANDIDATE name={name} applied={r['applied']} repro={r['repro']} p2p_new={r['p2p_new']} "
                  f"diff_lines={r['diff_lines']} ({r['why']})")
            reset(repo)
        results_path.write_text(json.dumps(results))
        print("Workspace reset to baseline. Next: candidates.py pick")
        return 0

    results = json.loads(results_path.read_text()) if results_path.exists() else {}
    usable = {n: r for n, r in results.items() if r["applied"] == "yes"}
    reset(repo)
    if not usable:
        print("PICKED name=none reason=no candidate applies: make the edit yourself with edit_file")
        return 0
    name = min(usable, key=lambda n: rank_key(usable[n]))
    r = usable[name]
    apply_sr(repo, (tmp / f"cand_{name}.sr").read_text())
    print(f"PICKED name={name} reason=repro {r['repro']}, new test failures {r['p2p_new']}, {r['diff_lines']} changed lines")
    print("Applied to /workspace. Next: check_patch.py, then submit_patch.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
