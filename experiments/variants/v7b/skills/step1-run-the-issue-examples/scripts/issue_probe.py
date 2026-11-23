"""Run the issue's own Python examples on the unchanged code, show what they print, and locate the code they use.

Why: a small model fixes far more tasks when the result of an experiment is already in its context, and it rarely
runs one when only told to. So the examples written in the issue are run for it, with no judgement needed.

  first call:   write the example with run_command (cat > /tmp/issue_example.py << 'EOF' ... EOF), then
                args={"file": "/tmp/issue_example.py", "expected": "<the output the issue says it should give, if any>"}
                (a short path keeps the tool call small: long code inside args can corrupt the call)
  or:           args={"code": "<the code>"} (same, inline)
  or:           args={"issue": "<the problem statement, verbatim>"}
                runs up to 3 Python examples (```python / py / pycon / unlabeled Python, >>> sessions) and compares
                each with the output block the issue shows after it (expected, or the reported buggy output);
                lists where the names the issue uses are defined, and the repo frames of any traceback.
  no example:   args={"code": "<a small script>"}   runs one experiment you write, stored like the others.
  after edits:  args={"after": "yes"}               re-runs every stored experiment: BEFORE vs AFTER.

Marker lines (first line of the output):
  ISSUE_PROBE examples=<found> ran=<run> bug_shown=<show the bug> frames=<repo traceback frames>
  ISSUE_PROBE_AFTER changed=<outputs that changed> now_expected=<now equal to the expected output> experiments=<n>
State lives in <repo>/.git/v7_probe/state.json (never part of the patch). Standard library only.
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

MAX_EXAMPLES = 3
DEFAULT_TIMEOUT = 15
TOTAL_SECONDS = 40
TAIL_LINES = 20
LINE_CHARS = 200
OUTPUT_CAP = 3500
MAX_LOCATIONS = 8
SKIP_DIRS = {".git", "node_modules", "build", "dist", "site-packages", "__pycache__", ".venv", "venv", ".tox"}
TEST_DIRS = {"tests", "test", "testing"}
DOC_DIRS = {"docs", "docs_src", "doc", "examples", "example", "scripts", "benchmarks", "bench", "tutorial"}
GENERIC_NAMES = {"get", "post", "put", "patch", "delete", "head", "run", "main", "init", "call", "send", "read", "write",
                 "open", "close", "start", "stop", "update", "items", "keys", "values", "copy", "format", "print", "self",
                 "app", "data", "value", "name", "test", "setup", "load", "dump", "parse", "render", "build", "create"}
LONG_SPAN = 300                      # definitions longer than this are listed after shorter ones and never suggested
STATE = Path(".git") / "v7_probe" / "state.json"
EXPECTED_WORDS = re.compile(r"expect|should|want|desired|instead of", re.I)
REPORTED_WORDS = re.compile(r"actual|output|got|result|currently|prints?|returns?|error|traceback|instead|but", re.I)
PY_LANGS = {"python", "py", "python3", "pycon", "ipython", ""}
RUNNER = r'''
import json, sys
mode, src = json.load(open(sys.argv[1]))
ns = {"__name__": "__main__"}
if mode == "session":
    for stmt in src:
        exec(compile(stmt, "<issue>", "single"), ns)
else:
    exec(compile(src, "<issue>", "exec"), ns)
'''


def find_repo(arg: str | None) -> Path:
    for cand in (arg, os.environ.get("PWD"), "/workspace", os.getcwd()):
        if cand and (Path(cand) / ".git").exists():
            return Path(cand)
    if arg:
        return Path(arg)
    sys.exit("repo not found: pass --repo /path/to/repo")


# ---- examples in the issue -----------------------------------------------------------------------------------------
def session_statements(block: str) -> tuple[list[str], str] | None:
    """A >>> session -> (statements, the output lines it shows)."""
    stmts, shown, current = [], [], None
    for line in block.splitlines():
        if line.startswith(">>> "):
            if current is not None:
                stmts.append(current)
            current = line[4:]
        elif line.startswith("... ") or line.rstrip() == "...":
            current = (current or "") + "\n" + line[4:]
        else:
            if current is not None:
                stmts.append(current)
                current = None
            if line.strip():
                shown.append(line)
    if current is not None:
        stmts.append(current)
    return (stmts, "\n".join(shown)) if stmts else None


def is_runnable(code: str) -> bool:
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return False
    return any(isinstance(n, (ast.Import, ast.ImportFrom, ast.Call)) for n in ast.walk(tree))


def label_of(text_before: str) -> str:
    lines = [ln for ln in text_before.strip().splitlines() if ln.strip()][-2:]
    tail = " ".join(lines)
    if EXPECTED_WORDS.search(tail):
        return "expected"
    if REPORTED_WORDS.search(tail):
        return "reported"
    return "shown"


def extract_examples(issue: str) -> tuple[list[dict], int]:
    blocks = [(m.group(1).strip().lower(), m.group(2), m.start(), m.end())
              for m in re.finditer(r"```[ \t]*([\w+-]*)[^\n]*\n(.*?)```", issue, re.S)]
    examples = []
    for i, (lang, body, _, end) in enumerate(blocks):
        if lang not in PY_LANGS:
            continue
        example = None
        if ">>> " in body:
            parsed = session_statements(body)
            if parsed and all(is_runnable(s) or _parses(s) for s in parsed[0]) and any(is_runnable(s) for s in parsed[0]):
                example = {"mode": "session", "source": parsed[0], "shown": parsed[1] or None,
                           "label": "shown" if parsed[1] else None}
        elif is_runnable(body):
            example = {"mode": "script", "source": body, "shown": None, "label": None}
        if example is None:
            continue
        if example["shown"] is None and i + 1 < len(blocks):
            nlang, nbody, nstart, _ = blocks[i + 1]
            between = issue[end:nstart]
            if not is_runnable(nbody) and len(between.strip()) < 300:
                example["shown"] = nbody.strip("\n")
                example["label"] = label_of(between)
        examples.append(example)
    return examples[:MAX_EXAMPLES], len(examples)


def _parses(src: str) -> bool:
    try:
        ast.parse(src)
        return True
    except SyntaxError:
        return False


# ---- running ---------------------------------------------------------------------------------------------------------
def run_example(example: dict, repo: Path, timeout: int) -> dict:
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1",
               PYTHONPATH=os.pathsep.join(p for p in (str(repo), str(repo / "src"), os.environ.get("PYTHONPATH")) if p))
    with tempfile.TemporaryDirectory() as tmp:
        payload, runner = Path(tmp) / "example.json", Path(tmp) / "run_example.py"
        payload.write_text(json.dumps([example["mode"], example["source"]]))
        runner.write_text(RUNNER)
        try:
            r = subprocess.run([sys.executable, "-B", str(runner), str(payload)], cwd=repo, env=env,
                               stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            return {"status": "TIMEOUT", "output": f"(no result after {timeout} s)", "exception": None}
    out = (r.stdout + r.stderr).strip()
    out = out.replace(str(runner), "<runner>").replace(str(repo) + os.sep, "")
    exc = None
    if r.returncode != 0:
        last = next((ln for ln in reversed(out.splitlines()) if ln.strip()), "")
        exc = last[:LINE_CHARS]
    return {"status": "OK" if r.returncode == 0 else "ERROR", "output": out, "exception": exc}


def repo_frames(output: str, repo: Path) -> list[str]:
    frames = []
    for path, line, func in re.findall(r'File "([^"]+)", line (\d+), in (\S+)', output):
        rel = path[len(str(repo)) + 1:] if path.startswith(str(repo)) else path
        if not rel.startswith(("/", "<")) and (repo / rel).is_file() and "site-packages" not in rel:
            frames.append(f"{rel}:{line} in {func}")
    return list(dict.fromkeys(frames))


def normalize(text: str) -> list[str]:
    return [" ".join(ln.split()) for ln in (text or "").strip().splitlines() if ln.strip()]


def missing_package(result: dict, repo: Path) -> str | None:
    """A third-party package missing in this sandbox (not the bug); a missing repo module is a real error."""
    m = re.search(r"No module named '([\w.]+)'", result.get("exception") or "")
    if not m:
        return None
    top = m.group(1).split(".")[0]
    in_repo = any((d / top).is_dir() or (d / f"{top}.py").is_file() for d in (repo, repo / "src"))
    return None if in_repo else top


def undefined_name(example: dict, result: dict) -> str | None:
    """NameError for a name the example never binds: the snippet is a fragment (e.g. a missing import)."""
    m = re.search(r"NameError: name '(\w+)' is not defined", result.get("exception") or "")
    if not m:
        return None
    src = example["source"] if example["mode"] == "script" else "\n".join(example["source"])
    try:
        tree = ast.parse(src)
    except SyntaxError:
        return m.group(1)
    bound = {a.asname or a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom))
             for a in n.names}
    bound |= {n.id for n in ast.walk(tree) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
    bound |= {n.name for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
    return None if m.group(1) in bound else m.group(1)


def compare(example: dict, result: dict, repo: Path) -> tuple[str, bool]:
    """(verdict line, shows the bug?)"""
    if result["status"] == "TIMEOUT":
        return "TIMEOUT: the example did not finish", False
    pkg = missing_package(result, repo)
    if pkg:
        return f"ENV: package '{pkg}' is not installed here (not the bug; the example cannot run)", False
    undefined = undefined_name(example, result)
    if undefined:
        return (f"INCOMPLETE: the example uses '{undefined}' without defining or importing it (a fragment of the "
                "issue, not the bug)"), False
    if result["exception"]:
        return f"raised: {result['exception']}", True
    shown = example.get("shown")
    if not shown:
        return "ran without error (the issue shows no output to compare with)", False
    same = normalize(result["output"])[-len(normalize(shown)):] == normalize(shown)
    label = example.get("label") or "shown"
    if label == "expected":
        return ("MATCHES the expected output" if same else "DIFFERS from the expected output"), not same
    if label == "reported":
        return ("same as the output the issue reports (the problem reproduces)" if same
                else "differs from the output the issue reports"), same
    return ("same as the output the issue shows" if same else "differs from the output the issue shows"), False


def tail(text: str, n: int = TAIL_LINES) -> str:
    lines = (text or "").splitlines()
    lines = [ln if len(ln) <= LINE_CHARS else ln[:LINE_CHARS] + " ..." for ln in lines]
    return "\n".join((["  ..."] if len(lines) > n else []) + lines[-n:])


# ---- locate ----------------------------------------------------------------------------------------------------------
def names_in(issue: str, examples: list[dict]) -> list[str]:
    """Names to locate, most specific first: imported by the examples, then `backticked` in the issue, then
    attributes the examples use. Generic names (get, run, app, ...) are left out."""
    imported, attrs = [], []
    for ex in examples:
        src = ex["source"] if ex["mode"] == "script" else "\n".join(ex["source"])
        try:
            tree = ast.parse(src)
        except SyntaxError:
            continue
        for n in ast.walk(tree):
            if isinstance(n, ast.ImportFrom):
                imported += [a.name for a in n.names if a.name != "*"]
            elif isinstance(n, ast.Attribute):
                attrs.append(n.attr)
    ticked = [w.split(".")[-1].rstrip("()") for w in re.findall(r"`([A-Za-z_][\w.]*)(?:\(\))?`", issue)]
    return [n for n in dict.fromkeys(imported + ticked + attrs)
            if len(n) > 2 and not n.isupper() and n.lower() not in GENERIC_NAMES]


def source_files(repo: Path, with_docs: bool = False):
    for root, dirs, files in os.walk(repo):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith(".") and d not in TEST_DIRS
                   and (with_docs or d not in DOC_DIRS)]
        for f in files:
            if f.endswith(".py") and not f.startswith("test_"):
                yield Path(root) / f


def locate(repo: Path, names: list[str], with_docs: bool = False) -> list[str]:
    wanted = {n: i for i, n in enumerate(names)}
    hits = []
    for f in source_files(repo, with_docs):
        try:
            text = f.read_text(errors="replace")
            if not any(n in text for n in wanted):
                continue
            tree = ast.parse(text)
        except (SyntaxError, ValueError, OSError):
            continue
        rel = f.relative_to(repo).as_posix()
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.name in wanted:
                head = text.splitlines()[node.lineno - 1].strip()
                long_ = node.end_lineno - node.lineno + 1 > LONG_SPAN
                hits.append((long_, wanted[node.name], rel.count("/"), f"{rel}:{node.lineno}-{node.end_lineno}  {head[:120]}"))
    return [h[-1] for h in sorted(hits)][:MAX_LOCATIONS]


def span_lines(location: str) -> int:
    m = re.match(r"\S+:(\d+)-(\d+)", location)
    return int(m.group(2)) - int(m.group(1)) + 1 if m else 0


# ---- state and output ------------------------------------------------------------------------------------------------
def load_state(repo: Path) -> dict:
    p = repo / STATE
    return json.loads(p.read_text()) if p.is_file() else {"experiments": []}


def save_state(repo: Path, state: dict) -> None:
    p = repo / STATE
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(state))


def cap(text: str) -> str:
    return text if len(text) <= OUTPUT_CAP else text[:OUTPUT_CAP - 40] + "\n... [output cut]"


def run_new(examples: list[dict], repo: Path, timeout: int, state: dict, origin: str) -> tuple[list[str], int, list[str]]:
    lines, shown_bug, frames = [], 0, []
    budget = TOTAL_SECONDS
    for ex in examples:
        res = run_example(ex, repo, max(1, min(timeout, budget)))
        budget -= timeout if res["status"] == "TIMEOUT" else 1
        verdict, bug = compare(ex, res, repo)
        shown_bug += bug
        fr = repo_frames(res["output"], repo)
        frames += fr
        k = len(state["experiments"]) + 1
        lines.append(f"[experiment {k}, {origin}] {verdict}")
        if res["exception"] or ex.get("label") != "expected" or not ex.get("shown"):
            lines.append(tail(res["output"]) or "  (no output)")
        if ex.get("shown") and res["status"] != "TIMEOUT" and not res["exception"]:
            lines.append(f"  issue shows ({ex.get('label')}): {' | '.join(normalize(ex['shown'])[:3])}")
            lines.append(f"  got: {' | '.join(normalize(res['output'])[-3:])}")
        if fr:
            lines.append("  repo frames: " + "; ".join(fr[:4]))
        state["experiments"].append({**ex, "before": res, "origin": origin})
    return lines, shown_bug, frames


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--issue", help="the problem statement, verbatim")
    ap.add_argument("--code", help="the issue's Python example (copied), or one small experiment you wrote")
    ap.add_argument("--expected", help="the output the issue says the example should give (optional)")
    ap.add_argument("--file", help="a file holding the example (written with run_command), e.g. /tmp/issue_example.py")
    ap.add_argument("--after", nargs="?", const="yes", help="re-run every stored experiment on the current code")
    ap.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT)
    ap.add_argument("--repo")
    args = ap.parse_args()
    repo = find_repo(args.repo)
    state = load_state(repo)

    if args.after:
        if not state["experiments"]:
            print("ISSUE_PROBE_AFTER changed=0 now_expected=0 experiments=0")
            print('No experiment stored yet: first call this script with args={"issue": "<the problem statement>"}.')
            return 0
        out, changed, now_expected = [], 0, 0
        for k, ex in enumerate(state["experiments"], 1):
            res = run_example(ex, repo, args.timeout)
            before = ex["before"]
            diff = normalize(res["output"]) != normalize(before["output"]) or res["status"] != before["status"]
            changed += diff
            verdict, _ = compare(ex, res, repo)
            hit = ex.get("label") == "expected" and verdict.startswith("MATCHES")
            now_expected += hit
            state_word = "CHANGED" if diff else "unchanged"
            out.append(f"[experiment {k}] {state_word}; " + ("now MATCHES the expected output" if hit else verdict))
            out.append(f"  before: {' | '.join(normalize(before['output'])[-3:]) or '(no output)'}")
            out.append(f"  after:  {' | '.join(normalize(res['output'])[-3:]) or '(no output)'}")
        print(f"ISSUE_PROBE_AFTER changed={changed} now_expected={now_expected} experiments={len(state['experiments'])}")
        if changed == 0:
            out.append("No experiment changed: the edit does not touch what the issue's examples exercise.")
        print(cap("\n".join(out)))
        return 0

    if args.file and not args.code:
        f = Path(args.file)
        if not f.is_file():
            print("ISSUE_PROBE examples=0 ran=0 bug_shown=0 frames=0")
            print(f"{f} not found. Write it first with run_command: cat > {f} << 'EOF' ... EOF, then call again.")
            return 0
        args.code = f.read_text()
    if args.code:
        example = {"mode": "session", "source": session_statements(args.code)[0], "shown": None, "label": None} \
            if ">>> " in args.code else {"mode": "script", "source": args.code, "shown": None, "label": None}
        if args.expected:
            example.update(shown=args.expected, label="expected")
        lines, bug, frames = run_new([example], repo, args.timeout, state, "the example")
        locations = list(dict.fromkeys(frames + locate(repo, names_in("", [example]))))[:MAX_LOCATIONS]
        save_state(repo, state)
        print(f"ISSUE_PROBE examples=1 ran=1 bug_shown={bug} frames={len(frames)}")
        print(cap(report(lines, locations, True)))
        return 0

    if not args.issue:
        print("ISSUE_PROBE examples=0 ran=0 bug_shown=0 frames=0")
        print('Call this script with args={"issue": "<the problem statement, verbatim>"}.')
        return 0

    examples, found = extract_examples(args.issue)
    state["issue_seen"] = True
    lines, bug, frames = run_new(examples, repo, args.timeout, state, "from the issue")
    with_docs = bool(re.search(r"\bdoc(s|umentation)?\b|tutorial", args.issue, re.I))
    locations = list(dict.fromkeys(frames + locate(repo, names_in(args.issue, examples), with_docs)))[:MAX_LOCATIONS]
    save_state(repo, state)
    print(f"ISSUE_PROBE examples={found} ran={len(examples)} bug_shown={bug} frames={len(frames)}")
    print(cap(report(lines, locations, bool(examples))))
    return 0


def report(lines: list[str], locations: list[str], ran: bool) -> str:
    body = ["EXPERIMENTS (run on the unchanged code)"]
    if ran:
        body += lines
    else:
        body.append("No runnable Python example in the issue. To check the behaviour yourself, run ONE small script: "
                    'args={"code": "<imports + the call the issue describes + print(...)>"}.')
    body.append("LOCATE (where the names used are defined; experiment frames first)")
    body += [f"  {loc}" for loc in locations] or ["  (no definition found for these names: use git grep)"]
    readable = [loc for loc in locations if span_lines(loc.split()[0]) <= LONG_SPAN or " in " in loc]
    top = readable[0].split()[0] if readable else None
    memo = "MEMO: " + (lines[0].split("] ", 1)[1][:120] if ran and lines else "no runnable example") + (
        f"; top location {top}" if top else "")
    body.append(memo)
    if top and re.match(r".+:\d+", top):
        path, rng = top.rsplit(":", 1)
        start = rng.split("-")[0].split(" ")[0]
        body.append(f"NEXT: read_file {path} start_line={start} (about 60 lines), then edit; after the edit call "
                    'this script with args={"after": "yes"}')
    return "\n".join(body)


if __name__ == "__main__":
    sys.exit(main())
