"""List the existing test files that actually exercise a source file, best first, and print the pytest command.

A test file scores when it imports the module (strongest), when its name matches the module, and when it uses the
classes or functions the source file defines. Tests that score 0 do not exercise your change: passing them is not
verification.

Usage (from the agent): run_skill_script(skill_name="step5-verify-with-repro-and-baseline-tests",
                                         file_path="scripts/find_related_tests.py", args=["path/to/edited.py"])
Paths are relative to the repo root. The repo is found from --repo, else $PWD, else /workspace.
"""

from __future__ import annotations

import argparse
import ast
import os
import re
import subprocess
import sys
from pathlib import Path

TOP = 8
RUN_MAX = 3
RUN_WITHIN = 2                                    # the command runs files within 2 points of the best
MAX_NAMES = 30
MAX_READ = 300_000
TEST_DIRS = {"tests", "test", "testing"}
SOURCE_ROOTS = ("src/", "lib/")


def find_repo(arg: str | None) -> Path:
    for cand in (arg, os.environ.get("PWD"), "/workspace", os.getcwd()):
        if cand and (Path(cand) / ".git").exists():
            return Path(cand)
    if arg:
        return Path(arg)
    sys.exit("repo not found: pass --repo /path/to/repo")


def module_name(rel: str) -> str:
    for root in SOURCE_ROOTS:
        if rel.startswith(root):
            rel = rel[len(root):]
    parts = rel[:-3].split("/") if rel.endswith(".py") else rel.split("/")
    if parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def defined_names(path: Path) -> list[str]:
    try:
        tree = ast.parse(path.read_text(errors="replace"))
    except SyntaxError:
        return []
    names = [n.name for n in tree.body
             if isinstance(n, ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef) and not n.name.startswith("_")]
    return names[:MAX_NAMES]


def test_files(repo: Path) -> list[str]:
    r = subprocess.run(["git", "ls-files", "*.py"], cwd=repo, capture_output=True, text=True)
    files = r.stdout.splitlines() if r.returncode == 0 else [
        str(p.relative_to(repo)) for p in repo.rglob("*.py") if ".git" not in p.parts]
    return [f for f in files if TEST_DIRS & set(f.split("/")[:-1])
            or Path(f).name.startswith("test_") or Path(f).name.endswith("_test.py")]


def score(text: str, dotted: str, stem: str, fname: str, names: list[str]) -> tuple[int, list[str]]:
    pts, why = 0, []
    parent, _, last = dotted.rpartition(".")
    imports = [rf"\bfrom\s+{re.escape(dotted)}\s+import\b", rf"\bimport\s+{re.escape(dotted)}\b"]
    if parent:
        imports.append(rf"\bfrom\s+{re.escape(parent)}\s+import\s+[^\n]*\b{re.escape(last)}\b")
    if dotted and any(re.search(p, text) for p in imports):
        pts, why = pts + 5, [*why, f"imports {dotted}"]
    if fname in (f"test_{stem}.py", f"{stem}_test.py"):
        pts, why = pts + 3, [*why, "file name matches"]
    used = [n for n in names if re.search(rf"\b{re.escape(n)}\b", text)][:3]
    if used:
        pts, why = pts + len(used), [*why, "uses " + ", ".join(used)]
    return pts, why


def rank(repo: Path, rel: str) -> list[tuple[int, str, list[str]]]:
    """(score, test file, reasons) for every test file that exercises `rel`, best first."""
    src = repo / rel
    dotted, stem, names = module_name(rel), src.stem, defined_names(src)
    ranked = []
    for t in test_files(repo):
        if t == rel:
            continue
        try:
            text = (repo / t).read_text(errors="replace")[:MAX_READ]
        except OSError:
            continue
        pts, why = score(text, dotted, stem, Path(t).name, names)
        if pts:
            ranked.append((pts, t, why))
    ranked.sort(key=lambda x: (-x[0], x[1]))
    return ranked


def best_files(ranked: list[tuple[int, str, list[str]]]) -> list[str]:
    """The files worth running: within RUN_WITHIN points of the best, at most RUN_MAX."""
    return [t for pts, t, _ in ranked[:RUN_MAX] if pts >= ranked[0][0] - RUN_WITHIN] if ranked else []


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("file", help="the source file you edited (relative to the repo root)")
    ap.add_argument("--repo")
    args = ap.parse_args()
    repo = find_repo(args.repo)
    rel = args.file.removeprefix("./") if not Path(args.file).is_absolute() else str(Path(args.file).relative_to(repo))
    if not (repo / rel).is_file():
        print(f"not found: {rel} (repo: {repo})")
        return 1
    ranked = rank(repo, rel)
    print(f"Tests that exercise {rel} (module {module_name(rel) or '?'}), best first:")
    if not ranked:
        print("  none found. No existing test imports this module: verify with a /tmp/check.py script instead.")
        return 0
    for pts, t, why in ranked[:TOP]:
        print(f"  {pts:>2}  {t}  ({'; '.join(why)})")
    print("\nRun the best ones (then read the FAILED lines):")
    print(f'  python -m pytest {" ".join(best_files(ranked))} -x -q > /tmp/out.txt 2>&1; echo "PYTEST_EXIT=$?"; '
          'tail -n 40 /tmp/out.txt')
    return 0


if __name__ == "__main__":
    sys.exit(main())
