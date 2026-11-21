"""Print the outline of a Python file: classes, functions and methods with their line ranges.

One call instead of paging through the file: read only the lines you need afterwards.

Usage (from the agent): run_skill_script(skill_name="step2-locate-code-with-grep-and-outline",
                                         file_path="scripts/outline_file.py", args={"path": "path/to/file.py"})
Paths are relative to the repo root. The repo is found from --repo, else $PWD, else /workspace.
"""

from __future__ import annotations

import argparse
import ast
import os
import re
import sys
from pathlib import Path

MAX_CHARS = 4500
MAX_LINE = 140                                   # long signatures are cut to one readable line
FALLBACK_DEF = re.compile(r"^(\s*)(async\s+def|def|class)\s+(\w+)")


def find_repo(arg: str | None) -> Path:
    for cand in (arg, os.environ.get("PWD"), "/workspace", os.getcwd()):
        if cand and (Path(cand) / ".git").exists():
            return Path(cand)
    if arg:
        return Path(arg)
    sys.exit("repo not found: pass --repo /path/to/repo")


def signature(node: ast.AST) -> str:
    if isinstance(node, ast.ClassDef):
        bases = ", ".join(ast.unparse(b) for b in node.bases)
        return f"class {node.name}({bases})" if bases else f"class {node.name}"
    kind = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"
    return f"{kind} {node.name}({ast.unparse(node.args)})"


def outline(tree: ast.Module) -> list[str]:
    lines: list[str] = []

    def walk(body: list[ast.stmt], depth: int) -> None:
        for node in body:
            if isinstance(node, ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
                deco = "".join(f"@{ast.unparse(d)} " for d in node.decorator_list)
                line = f"L{node.lineno}-{node.end_lineno}: {'    ' * depth}{deco}{signature(node)}"
                lines.append(line if len(line) <= MAX_LINE else line[:MAX_LINE - 4] + " ...)")
                if isinstance(node, ast.ClassDef):
                    walk(node.body, depth + 1)
            elif isinstance(node, ast.Assign | ast.AnnAssign) and depth == 0:
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                names = [t.id for t in targets if isinstance(t, ast.Name) and t.id.isupper()]
                if names:
                    lines.append(f"L{node.lineno}: {', '.join(names)} = ...")

    walk(tree.body, 0)
    return lines


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("file", nargs="?")
    ap.add_argument("--path", help="same as the positional file (run_skill_script args={\"path\": ...})")
    ap.add_argument("--repo")
    args = ap.parse_args()
    args.file = args.path or args.file
    if not args.file:
        ap.error("give the file: args={\"path\": \"pkg/module.py\"}")
    repo = find_repo(args.repo)
    path = Path(args.file) if Path(args.file).is_absolute() else repo / args.file
    if not path.is_file():
        print(f"not found: {args.file} (repo: {repo})")
        return 1
    text = path.read_text(errors="replace")
    try:
        lines = outline(ast.parse(text))
        how = "ast"
    except SyntaxError as e:
        how = f"regex (file does not parse: line {e.lineno})"
        lines = [f"L{i}: {m.group(1)}{m.group(2)} {m.group(3)}"
                 for i, ln in enumerate(text.splitlines(), 1) if (m := FALLBACK_DEF.match(ln))]
    head = f"{path.relative_to(repo) if path.is_relative_to(repo) else path}: {len(text.splitlines())} lines ({how})"
    out = "\n".join([head, *lines]) if lines else head + "\n(no classes or functions)"
    if len(out) > MAX_CHARS:
        out = out[:MAX_CHARS] + "\n… (outline truncated; use git grep -n for a specific name)"
    print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
