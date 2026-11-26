"""fixloop: the bookkeeping steps of a fix, run for the model (locate, show the bug, verify).

  start <symbol>        grep the symbol, name the closest test file, show the file's git history, open the notes
  repro                 run /tmp/cases.py (lines like `case("empty", lambda: f(""), 0)`): one CASE line each,
                        exceptions as repr(e) + where; once the code is edited, BEFORE (original) vs NOW
  verify [test_file]    syntax check of changed files, the cases, pytest on the test file; a failing test is rerun on
                        the original code and labelled NEW (yours) or PRE-EXISTING; prints the notes

Every output starts with a one-line summary and stays under OUTPUT_CAP characters (the harness keeps only the first
5,000). Results are appended to /tmp/notes.md, which `verify` prints, so they survive context compaction.
State lives in <tmp>/fixloop/ (see tmp_dir); nothing is written into the repo. Standard library only.
"""

from __future__ import annotations

import ast
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

# ---- rung flags (the only lines that differ between bundle copies) ----
CLOCK = False         # print ELAPSED / SCRIPT CALLS on every output
NEXT_RULES = False    # end every output with a computed NEXT: line
PLAYBOOK = False      # add one hint matched to the failure type
# ---- end of rung flags ----

CHECKPOINT_SECONDS = 240      # no CASE has ever failed by then: low promise
SOFT_LIMIT_SECONDS = 420      # stop repairing after this
MAX_REPAIRS = 2               # verify rounds with a failure before "stop repairing"
CASE_TIMEOUT = 20
PYTEST_TIMEOUT = 150
OUTPUT_CAP = 4500
VALUE_CHARS = 120
GREP_HITS = 15
LOG_COMMITS = 8
TRACE_LINES = 30
NOTES_LINES = 25
FAILED_SHOWN = 10
BASELINE_RERUN = 5
TEST_DIRS = ("tests", "test", "testing")
BASELINE_TAG = "_swegemma_baseline"
CASE_MARK = "@@FIXLOOP@@ "

RUNNER = r'''
import json, os, sys, traceback
REPO, CASES, MARK = sys.argv[1], sys.argv[2], sys.argv[3]
sys.path.insert(0, REPO)
_MISSING = object()

RUNNER_FILE = os.path.abspath(sys.argv[0])

def _emit(rec):
    sys.stdout.flush()
    print("\n" + MARK + json.dumps(rec), flush=True)

def _where(tb):
    frames = [f for f in traceback.extract_tb(tb) if os.path.abspath(f.filename) != RUNNER_FILE]
    in_repo = [f for f in frames if f.filename.startswith(REPO + os.sep)]
    if in_repo:
        return f"{os.path.relpath(in_repo[-1].filename, REPO)}:{in_repo[-1].lineno}"
    own = [f for f in frames if f.filename == CASES]
    return f"cases.py:{own[-1].lineno}" if own else ""

def _is_exc(x):
    return isinstance(x, type) and issubclass(x, BaseException)

def case(label, fn, expected=_MISSING):
    rec = {"label": str(label), "expected": None if expected is _MISSING else
           (expected.__name__ if _is_exc(expected) else repr(expected))}
    try:
        got = fn()
    except BaseException as e:
        rec["got"] = repr(e)
        rec["where"] = _where(e.__traceback__)
        rec["ok"] = None if expected is _MISSING else bool(_is_exc(expected) and isinstance(e, expected))
    else:
        rec["got"] = repr(got) + (" (no exception)" if _is_exc(expected) else "")
        rec["ok"] = None if expected is _MISSING else (False if _is_exc(expected) else bool(got == expected))
    _emit(rec)

try:
    src = open(CASES).read()
    exec(compile(src, CASES, "exec"), {"__name__": "__main__", "case": case})
except BaseException as e:
    _emit({"setup_error": repr(e), "where": _where(e.__traceback__)})
'''

PLAYBOOK_LINES = (
    (re.compile(r"SyntaxError|IndentationError"), "re-read the edited lines (at most 40) and fix the indentation or syntax"),
    (re.compile(r"NameError|ImportError|ModuleNotFoundError"),
     "a name is missing: re-add the import or definition you removed or renamed"),
    (re.compile(r"TypeError.*(argument|keyword)"),
     "a signature changed: keep the old parameters working (add new ones, do not rename)"),
    (re.compile(r"AttributeError"), "check the exact attribute and method names the issue and the tests use"),
    (re.compile(r"AssertionError|assert "),
     "you changed existing behaviour: narrow the change to the case the issue names; never delete a check"),
)
CASES_PLAYBOOK = "your cases still fail: compare expected and got above; the fix is not on the code path the cases run"


# ---- small helpers --------------------------------------------------------------------------------------------------
def find_repo(arg: str | None) -> Path:
    for cand in (arg, os.environ.get("PWD"), os.environ.get("PYTHONPATH", "").split(os.pathsep)[0], "/workspace",
                 os.getcwd()):
        if cand and (Path(cand) / ".git").exists():
            return Path(cand)
    sys.exit("fixloop: repo not found (pass --repo /path/to/repo)")


def tmp_dir() -> Path:
    """Where the model's /tmp is: the harness's subprocess sandbox rewrites "/tmp" only in command text and points
    TEST_TMPDIR / TMPDIR at the task's own tmp folder; the docker sandbox sets TEST_TMPDIR=/tmp."""
    for key in ("FIXLOOP_TMP", "TEST_TMPDIR", "TMPDIR"):
        if os.environ.get(key):
            return Path(os.environ[key])
    return Path("/tmp")


def now() -> float:
    return float(os.environ.get("FIXLOOP_NOW") or time.time())


def git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True)


def child_env() -> dict:
    return {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}


def clip(text: str, n: int = VALUE_CHARS) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= n else text[: n - 3] + "..."


def mmss(seconds: float) -> str:
    seconds = max(0, int(seconds))
    return f"{seconds // 60}m{seconds % 60:02d}s"


def is_test_path(path: str) -> bool:
    name = Path(path).name
    return (path.split("/")[0] in TEST_DIRS or "/tests/" in f"/{path}" or name.startswith("test_")
            or name.endswith("_test.py") or name == "conftest.py")


def agent_start(repo: Path) -> float | None:
    """The harness commits and tags _swegemma_baseline as the last setup step, right before the agent starts."""
    out = git(repo, "log", "-1", "--format=%ct", BASELINE_TAG).stdout.strip()
    return float(out) if out.isdigit() else None


class State:
    """Counters kept between calls in $FIXLOOP_TMP/fixloop/state.json."""

    def __init__(self, repo: Path) -> None:
        self.dir = tmp_dir() / "fixloop"
        self.dir.mkdir(parents=True, exist_ok=True)
        self.path = self.dir / "state.json"
        self.data = {"t0": None, "calls": 0, "verifies": 0, "repairs": 0, "bug_shown": False, "test_file": None}
        if self.path.exists():
            try:
                self.data.update(json.loads(self.path.read_text()))
            except ValueError:
                pass
        if self.data["t0"] is None:
            self.data["t0"] = agent_start(repo) or now()
        self.data["calls"] += 1

    def __getitem__(self, key: str):
        return self.data[key]

    def __setitem__(self, key: str, value) -> None:
        self.data[key] = value

    @property
    def elapsed(self) -> float:
        return now() - self.data["t0"]

    def save(self) -> None:
        self.path.write_text(json.dumps(self.data))


class Notes:
    """/tmp/notes.md: the model's own lines (contract) plus one line per fixloop result."""

    def __init__(self) -> None:
        self.path = tmp_dir() / "notes.md"

    def add(self, line: str) -> None:
        with self.path.open("a") as f:
            f.write(line.rstrip() + "\n")

    def text(self) -> str:
        if not self.path.exists():
            return "(no notes yet)"
        lines = self.path.read_text().splitlines()
        if len(lines) > NOTES_LINES:
            lines = [f"... ({len(lines) - NOTES_LINES} earlier lines in /tmp/notes.md)"] + lines[-NOTES_LINES:]
        return "\n".join(lines)


class Output:
    """Summary first, then sections; the whole text is capped below the harness's 5,000-character cut."""

    def __init__(self, state: State) -> None:
        self.state = state
        self.summary = ""
        self.sections: list[str] = []
        self.next = ""

    def add(self, text: str) -> None:
        if text:
            self.sections.append(text.rstrip())

    def render(self) -> str:
        head = []
        if CLOCK:
            head.append(f"ELAPSED {mmss(self.state.elapsed)} | SCRIPT CALLS {self.state['calls']}")
        head.append(self.summary)
        tail = [f"NEXT: {self.next}"] if NEXT_RULES and self.next else []
        budget = OUTPUT_CAP - sum(len(x) + 1 for x in head + tail)
        body = []
        for s in self.sections:
            if len(s) + 1 > budget:
                if budget > 80:
                    body.append(s[: budget - 40].rstrip() + "\n... [cut by fixloop]")
                break
            body.append(s)
            budget -= len(s) + 1
        return "\n".join(head + body + tail)


# ---- the code under test, before and after ------------------------------------------------------------------------
def has_edit(repo: Path) -> bool:
    return bool(git(repo, "status", "--porcelain", "--untracked-files=no").stdout.strip())


class Baseline:
    """Run something on the original code: stash tracked edits, run, always restore."""

    def __init__(self, repo: Path) -> None:
        self.repo = repo

    def run(self, fn):
        before = len(git(self.repo, "stash", "list").stdout.splitlines())
        git(self.repo, "stash", "push", "-q")
        stashed = len(git(self.repo, "stash", "list").stdout.splitlines()) > before
        try:
            return fn()
        finally:
            if stashed:
                pop = git(self.repo, "stash", "pop", "-q")
                if pop.returncode != 0:
                    print(f"fixloop WARNING: could not restore your edit: {pop.stderr.strip()} (run git stash pop)")


def run_cases(repo: Path, cases: Path) -> dict:
    runner = tmp_dir() / "fixloop" / "runner.py"
    runner.write_text(RUNNER)
    try:
        p = subprocess.run([sys.executable, str(runner), str(repo), str(cases), CASE_MARK], cwd=repo, env=child_env(),
                           capture_output=True, text=True, timeout=CASE_TIMEOUT, stdin=subprocess.DEVNULL)
        out, err, timed_out = p.stdout, p.stderr, False
    except subprocess.TimeoutExpired as e:
        out = e.stdout.decode() if isinstance(e.stdout, bytes) else (e.stdout or "")
        err, timed_out = "", True
    recs, other = [], []
    for line in out.split("\n"):
        if line.startswith(CASE_MARK):
            recs.append(json.loads(line[len(CASE_MARK):]))
        elif line.strip():
            other.append(line)
    return {"cases": [r for r in recs if "label" in r], "setup": next((r for r in recs if "setup_error" in r), None),
            "printed": other[-5:], "stderr": err.strip().splitlines()[-5:], "timed_out": timed_out}


def verdict(rec: dict) -> str:
    return {True: "PASS", False: "FAIL", None: "SHOWN"}[rec["ok"]]


def got_text(rec: dict) -> str:
    where = f" at {rec['where']}" if rec.get("where") else ""
    return clip(rec["got"]) + where


def describe_run(result: dict) -> list[str]:
    lines = []
    if result["setup"]:
        s = result["setup"]
        lines.append(f"CASES FILE ERROR: {clip(s['setup_error'])}" + (f" at {s['where']}" if s.get("where") else ""))
    if result["timed_out"]:
        lines.append(f"CASES TIMED OUT after {CASE_TIMEOUT}s (a case waits for input or loops)")
    if result["printed"]:
        lines.append("printed: " + " | ".join(clip(x, 80) for x in result["printed"]))
    return lines


def case_report(repo: Path, cases: Path) -> tuple[list[str], dict]:
    """CASE lines for the current code, with BEFORE columns when the code is edited."""
    now_run = run_cases(repo, cases)
    edited = has_edit(repo)
    before_run = Baseline(repo).run(lambda: run_cases(repo, cases)) if edited else None
    lines = []
    before_by_label = {r["label"]: r for r in (before_run or {}).get("cases", [])}
    for rec in now_run["cases"]:
        exp = f"expected {clip(rec['expected'])}" if rec["expected"] is not None else "no expected value"
        if before_run is not None:
            b = before_by_label.get(rec["label"])
            before = f"before {got_text(b)} -> {verdict(b)}" if b else "before (not run)"
            lines.append(f"CASE {rec['label']}: {exp} | {before} | now {got_text(rec)} -> {verdict(rec)}")
        else:
            lines.append(f"CASE {rec['label']}: {exp}, got {got_text(rec)} -> {verdict(rec)}")
    lines += describe_run(now_run)
    if before_run is not None and before_run["setup"] and not now_run["setup"]:
        lines.append(f"(original code: {clip(before_run['setup']['setup_error'])})")
    stats = {
        "n": len(now_run["cases"]),
        "passed": sum(r["ok"] is True for r in now_run["cases"]),
        "failed": sum(r["ok"] is False for r in now_run["cases"]) + bool(now_run["setup"]) + now_run["timed_out"],
        "before_failed": sum(r["ok"] is False for r in (before_run or now_run)["cases"]) + bool(
            (before_run or now_run)["setup"]),
        "edited": edited,
    }
    return lines, stats


# ---- subcommands ----------------------------------------------------------------------------------------------------
def closest_test(repo: Path, src: str | None) -> str | None:
    tests = [t for t in git(repo, "ls-files", "*.py").stdout.splitlines() if is_test_path(t) and t.endswith(".py")
             and Path(t).name != "conftest.py"]
    if not src or not tests:
        return None
    stem = Path(src).stem.lstrip("_")
    by_name = [t for t in tests if stem and stem in Path(t).stem]
    if by_name:
        return sorted(by_name, key=lambda t: (len(Path(t).stem), t))[0]
    module = src[:-3].replace("/", ".")
    hits = git(repo, "grep", "-l", "-F", module.split(".", 1)[-1] if "." in module else module, "--", *tests).stdout
    return hits.splitlines()[0] if hits else None


def cmd_start(repo: Path, args: list[str], state: State, out: Output, notes: Notes) -> None:
    symbol = " ".join(args).strip()
    if not symbol:
        out.summary = "START: give the most specific name or string from the issue, e.g. [\"start\", \"parse_size\"]"
        out.next = "run start again with a name from the issue"
        return
    grep = git(repo, "grep", "-n", "-I", "-F", symbol, "--", "*.py").stdout.splitlines()
    src_hits = [h for h in grep if not is_test_path(h.split(":", 1)[0])]
    test_hits = [h for h in grep if is_test_path(h.split(":", 1)[0])]
    files: dict[str, int] = {}
    for h in src_hits:
        files[h.split(":", 1)[0]] = files.get(h.split(":", 1)[0], 0) + 1
    best = max(files, key=lambda f: (files[f], -len(f))) if files else None
    test = closest_test(repo, best)
    state["test_file"] = test
    out.summary = (f"START '{clip(symbol, 60)}': {len(src_hits)} source hits in {len(files)} files, "
                   f"{len(test_hits)} test hits" + (f"; top file {best}" if best else ""))
    shown = (src_hits + test_hits)[:GREP_HITS]
    out.add("GREP:\n" + "\n".join(clip(h, 160) for h in shown) if shown else "GREP: no hits (try a shorter name)")
    out.add(f"CLOSEST TEST: {test}" if test else "CLOSEST TEST: none found (use find tests -name '*<module>*')")
    if best:
        log = git(repo, "log", "--oneline", f"-n{LOG_COMMITS}", "--", best).stdout.strip().splitlines()
        out.add(f"HISTORY of {best} (git show <sha> to see a past fix):\n" + "\n".join(clip(x, 100) for x in log)
                if len(log) > 1 else f"HISTORY of {best}: no earlier commits")
    if not (tmp_dir() / "notes.md").exists():
        notes.add("# NOTES (fixloop adds a line after every step; you may add your own lines with cat >> /tmp/notes.md)")
    notes.add(f"LOCATION: {best or '?'} | TEST: {test or '?'}" + (f" | {mmss(state.elapsed)}" if CLOCK else ""))
    first_line = src_hits[0].split(":")[1] if src_hits else "?"
    out.next = (f"read {best} around line {first_line} and {test or 'the closest test'} (at most 60 lines each), "
                f"then write /tmp/cases.py and run repro" if best else "search again with a shorter or different name")


def cmd_repro(repo: Path, args: list[str], state: State, out: Output, notes: Notes) -> None:
    cases = tmp_dir() / "cases.py"
    if not cases.exists():
        out.summary = "REPRO: /tmp/cases.py not found"
        out.add("Write it with one run_command heredoc: imports, then one line per case, e.g.\n"
                "case(\"empty\", lambda: parse_size(\"\"), 0)\ncase(\"bad unit\", lambda: parse_size(\"5XB\"), ValueError)")
        out.next = "write /tmp/cases.py, then run repro"
        return
    lines, st = case_report(repo, cases)
    if st["before_failed"]:
        state["bug_shown"] = True
    where = "after your edit" if st["edited"] else "on the current code"
    out.summary = f"REPRO {where}: {st['passed']}/{st['n']} PASS, {st['failed']} FAIL" + (
        f" (original code: {st['before_failed']} FAIL)" if st["edited"] else "")
    out.add("\n".join(lines))
    notes.add(f"REPRO: {st['passed']}/{st['n']} PASS {where}" + (f" | {mmss(state.elapsed)}" if CLOCK else ""))
    if st["edited"]:
        out.next = ("all cases pass: run verify with the closest test file" if st["failed"] == 0 and st["n"]
                    else "some cases still fail: fix the code path they run, then run repro again")
    elif st["before_failed"]:
        out.next = "the bug is shown: make the minimal edit so the FAIL cases pass, then run verify"
    elif state.elapsed > CHECKPOINT_SECONDS:
        out.next = ("low promise (no case shows the bug yet): make the minimal edit the issue asks for now, "
                    "run verify once, then submit")
    else:
        out.next = ("no case shows the bug: add one case closer to the issue's own example (one more try at most), "
                    "or go on to the edit")


def run_pytest(repo: Path, targets: list[str], extra: list[str]) -> tuple[int | str, str]:
    try:
        p = subprocess.run([sys.executable, "-m", "pytest", *targets, "-q", "-rfE", "-p", "no:cacheprovider", *extra],
                           cwd=repo, env=child_env(), capture_output=True, text=True, timeout=PYTEST_TIMEOUT,
                           stdin=subprocess.DEVNULL)
        return p.returncode, p.stdout + p.stderr
    except subprocess.TimeoutExpired:
        return "TIMEOUT", ""


def failed_ids(text: str) -> list[str]:
    ids = []
    for line in text.splitlines():
        m = re.match(r"^(FAILED|ERROR) (\S+)", line)
        if m and m.group(2) not in ids:
            ids.append(m.group(2))
    return ids


def changed_py(repo: Path) -> list[str]:
    tracked = git(repo, "diff", "--name-only", "HEAD").stdout.split()
    new = git(repo, "ls-files", "--others", "--exclude-standard").stdout.split()
    return [f for f in tracked + new if f.endswith(".py") and (repo / f).exists() and not f.startswith(".adk_exec")]


def pick_test(repo: Path, arg: str | None, from_start: str | None) -> tuple[str | None, str]:
    """The test file to run: the argument if it is a test file; else the closest test of the argument (a source file)
    or of the first changed file; else the one `start` found."""
    if arg and is_test_path(arg):
        return arg, ""
    src = arg if arg and arg.endswith(".py") and (repo / arg).exists() else None
    if src is None:
        src = next((f for f in changed_py(repo) if not is_test_path(f)), None)
    test = (closest_test(repo, src) if src else None) or from_start
    if arg and test:
        return test, f"({arg} is not a test file: running the closest test, {test})"
    if arg:
        return None, f"({arg} is not a test file and no test file was found for it)"
    return test, ""


def playbook_line(text: str) -> str | None:
    for pattern, line in PLAYBOOK_LINES:
        if pattern.search(text):
            return line
    return None


def cmd_verify(repo: Path, args: list[str], state: State, out: Output, notes: Notes) -> None:
    state["verifies"] += 1
    n = state["verifies"]
    clock = f" | {mmss(state.elapsed)}" if CLOCK else ""
    for f in changed_py(repo):
        try:
            ast.parse((repo / f).read_text(), f)
        except SyntaxError as e:
            out.summary = f"VERIFY #{n}: SYNTAX ERROR in {f}:{e.lineno}: {e.msg}"
            out.add(f"line {e.lineno}: {clip(e.text or '', 160)}")
            if PLAYBOOK:
                out.add("PLAYBOOK: " + PLAYBOOK_LINES[0][1])
            notes.add(f"VERIFY #{n}: SYNTAX ERROR {f}:{e.lineno}{clock}")
            out.next = f"fix the syntax error in {f} line {e.lineno}, then run verify again"
            state["repairs"] += 1
            return
    cases = tmp_dir() / "cases.py"
    case_lines, st = case_report(repo, cases) if cases.exists() else ([], {"n": 0, "passed": 0, "failed": 0})
    test, test_note = pick_test(repo, args[0] if args else None, state["test_file"])
    if test_note:
        out.add(test_note)
    new, pre, trace, exit_code = [], [], "", "SKIPPED (no test file)"
    if test:
        exit_code, text = run_pytest(repo, [test], [])
        if exit_code == 1:
            ids = failed_ids(text)
            base_code, base_text = Baseline(repo).run(lambda: run_pytest(repo, ids[:BASELINE_RERUN], []))
            base_failed = set(failed_ids(base_text)) if base_code != "TIMEOUT" else set()
            pre = [i for i in ids if i in base_failed]
            new = [i for i in ids if i not in base_failed]
            if new:
                _, short = run_pytest(repo, new[:1], ["-x", "--tb=short"])
                trace = "\n".join(line[:200] for line in short.strip().splitlines()[-TRACE_LINES:])
        elif exit_code not in (0, "TIMEOUT"):
            trace = "\n".join(text.strip().splitlines()[-8:])
    cases_ok = st["failed"] == 0
    tests_ok = exit_code == 0 or (exit_code == 1 and not new)
    could_not_run = exit_code not in (0, 1)
    label = {0: "0 (pass)", 1: "1 (failures)", 2: "2 (could not run: collection error)", 4: "4 (could not run)",
             5: "5 (no tests ran)"}.get(exit_code, str(exit_code)) if isinstance(exit_code, int) else exit_code
    summary = f"VERIFY #{n}: SYNTAX ok, CASES {st['passed']}/{st['n']} PASS, PYTEST_EXIT={label}"
    if exit_code == 1:
        summary += f" ({len(new)} NEW, {len(pre)} PRE-EXISTING)"
    out.summary = summary
    if case_lines:
        out.add("\n".join(case_lines))
    if new:
        out.add("NEW failures (yours, not on the original code):\n" + "\n".join(new[:FAILED_SHOWN]))
    if pre:
        out.add("PRE-EXISTING failures (also fail on the original code; ignore them):\n" + "\n".join(pre[:FAILED_SHOWN]))
    if trace:
        out.add(f"first failure ({'pytest -x --tb=short' if exit_code == 1 else 'pytest output'}, last lines):\n{trace}")
    passed = cases_ok and (tests_ok or could_not_run)
    if PLAYBOOK and not passed:
        if new:
            hint = playbook_line(trace) or "narrow the change to what the issue names; never delete a check"
        else:
            hint = CASES_PLAYBOOK
        out.add("PLAYBOOK: " + hint)
    notes.add(f"VERIFY #{n}: CASES {st['passed']}/{st['n']}, PYTEST_EXIT={exit_code}"
              + (f", NEW {len(new)}, PRE {len(pre)}" if exit_code == 1 else "") + clock)
    out.add("NOTES (/tmp/notes.md):\n" + notes.text())
    if passed:
        out.next = "run git status --short, remove scratch files you created in /workspace, call submit_patch, reply Done"
        return
    state["repairs"] += 1
    if state["repairs"] > MAX_REPAIRS or state.elapsed > SOFT_LIMIT_SECONDS:
        out.next = "stop repairing: call submit_patch now with your current edit (undo it first only if it made more cases fail)"
    elif not state["bug_shown"] and state.elapsed > CHECKPOINT_SECONDS:
        out.next = "low promise: make the minimal edit the issue asks for, run verify once more, then submit"
    else:
        what = "the NEW failure shown above" if new else "the failing cases"
        out.next = (f"fix {what} (narrow the change, never delete a check), then run verify again "
                    f"(repair {state['repairs']} of {MAX_REPAIRS})")


COMMANDS = {"start": cmd_start, "repro": cmd_repro, "verify": cmd_verify}


def main(argv: list[str]) -> int:
    repo_arg = None
    if "--repo" in argv:
        i = argv.index("--repo")
        repo_arg = argv[i + 1]
        argv = argv[:i] + argv[i + 2:]
    if not argv or argv[0] not in COMMANDS:
        print("usage: fixloop.py start <symbol> | repro | verify [test_file]")
        return 2
    repo = find_repo(repo_arg)
    state, notes = State(repo), Notes()
    out = Output(state)
    COMMANDS[argv[0]](repo, argv[1:], state, out, notes)
    state.save()
    print(out.render())
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
