"""Label why each agent run failed, with Claude as the judge (headless `claude -p`, subscription auth).

For every task of a run (local layout or Kaggle `debug_out/` layout) it builds a dossier: the statement the agent saw,
facts measured by code (grade, calls, timeouts, pytest runs, files vs the reference), the numbered timeline, the
agent's patch, the reference patch, the hidden tests and their output. Claude labels it with the fixed codebook
(`codebook.py`); labels that contradict the facts are kept but reported as conflicts.

Writes, per run:
  <run>/analysis/judge/<id>.json        judgement + facts + conflicts (cached by codebook version and input hash)
  <run>/analysis/judge/<id>.dossier.md  with --dry-run only (what the judge would see; no Claude call)
  <run>/analysis/failure_modes.md       counts by primary label, phase, fixable_by; per-task table

Grades: Kaggle runs are graded from `<run>/regraded/` when it exists (local Docker re-grade = the truth).
Auth: never with ANTHROPIC_API_KEY (refuses to start if it is set) and never `--bare` (API-key only).
Held-out rule: OOD-45 runs may be labelled for reporting, never used to tune the agent.

Usage (.venv):
    python src/llm_judge/judge_traces.py data/local_eval/runs/v3b_e4b_dev24_merged            # judge + report
    python src/llm_judge/judge_traces.py data/runs/v2_31b_dev12 --dry-run                     # dossiers only
    python src/llm_judge/judge_traces.py <run> --tasks rich_3296,fastapi_14266 --force
    python src/llm_judge/judge_traces.py <run> --escalate                    # re-judge low confidence with opus
    python src/llm_judge/judge_traces.py --compare runs/v2_a,runs/v2_b runs/v3b                # failure-mode deltas
    python src/llm_judge/judge_traces.py --eval-seed                         # judge vs experiments/judge_results seed
"""

from __future__ import annotations

import argparse
import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from collections import Counter
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

from common.constants import OOD45_TASKS_FILE, PUBLIC_TASKS_FILE, REPO_ROOT
from common.repo_utils import RunLayout, as_bool, diff_files, now, read_id_file
from llm_judge import constants as C
from llm_judge.codebook import (
    CONFIDENCE,
    FIX_TYPES,
    LABELS,
    RESOLVED_LABELS,
    codebook_version,
    fact_conflicts,
    json_schema,
    label_ids,
    system_prompt,
)
from utils import constants as UC
from utils.analyze_run import RunAnalysis, TraceSummary, parse_observation, short

TASK_SOURCES = {"public": (PUBLIC_TASKS_FILE,), "ood45": (OOD45_TASKS_FILE,), "all": (PUBLIC_TASKS_FILE, OOD45_TASKS_FILE)}


# ---- stateless helpers ---------------------------------------------------------------------------------------------
def load_tasks(files: list[Path] | tuple[Path, ...]) -> dict[str, dict]:
    tasks: dict[str, dict] = {}
    for f in files:
        if Path(f).exists():
            tasks.update({t["instance_id"]: t for t in map(json.loads, Path(f).read_text().splitlines()) if t})
    return tasks


def child_env(env: Mapping[str, str]) -> dict[str, str]:
    """The environment for the Claude CLI: everything except API keys (the subscription login is used instead)."""
    return {k: v for k, v in env.items() if k not in C.FORBIDDEN_ENV}


def find_claude_binary() -> Path:
    """$CLAUDE_BIN, `claude` on PATH, $CLAUDE_CODE_EXECPATH, or the newest VS Code extension build."""
    for candidate in (os.environ.get(C.CLAUDE_BIN_ENV), shutil.which("claude"), os.environ.get(C.CLAUDE_EXECPATH_ENV)):
        if candidate and Path(candidate).is_file():
            return Path(candidate)

    def version(p: Path) -> tuple[int, ...]:
        m = re.search(r"claude-code-(\d+(?:\.\d+)*)", str(p))
        return tuple(int(x) for x in m.group(1).split(".")) if m else ()

    builds = sorted(map(Path, glob.glob(os.path.expanduser(C.VSCODE_CLAUDE_GLOB))), key=version)
    if builds:
        return builds[-1]
    raise FileNotFoundError(f"Claude CLI not found: set ${C.CLAUDE_BIN_ENV} to the `claude` binary")


def cut(text: str, n: int, what: str) -> str:
    return text if len(text) <= n else text[:n] + f"\n… [truncated: {what} has {len(text)} chars, first {n} shown]\n"


def tail(text: str, n: int) -> str:
    return text if len(text) <= n else f"[… first {len(text) - n} chars omitted]\n" + text[-n:]


def fenced(text: str, lang: str = "") -> str:
    return f"```{lang}\n{text.rstrip()}\n```" if text.strip() else "_(empty)_"


# ---- dossier ------------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Dossier:
    task_id: str
    text: str
    facts: dict

    @property
    def input_hash(self) -> str:
        return hashlib.sha256(self.text.encode()).hexdigest()[:16]


class DossierBuilder:
    """Everything the judge sees about one task of one run."""

    def __init__(self, run: Path, tasks: dict[str, dict]) -> None:
        name = Path(run).name
        if name == UC.REGRADED_DIR_NAME or name.startswith(UC.REGRADED_AT_GLOB.rstrip("*")):
            raise ValueError(f"{run} holds only grades: judge its run folder ({Path(run).parent}), which reads them")
        self.analysis = RunAnalysis(run)
        self.layout = RunLayout.of(run)
        self.run = self.layout.run
        self.tasks = tasks

    @cached_property
    def rows(self) -> dict[str, dict]:
        return {r["instance_id"]: r for r in self.analysis.rows()}

    @cached_property
    def regraded(self) -> dict[str, dict]:
        f = self.layout.regraded_dir / "summary.csv"
        return {r["instance_id"]: r for r in RunAnalysis(self.layout.regraded_dir).rows()} if f.exists() else {}

    def task_ids(self) -> list[str]:
        return [t for t in self.rows if t in self.tasks]

    def patch(self, task_id: str) -> str:
        f = self.layout.patches_dir / f"{task_id}.patch"
        return f.read_text(errors="replace") if f.exists() else ""

    def test_output(self, task_id: str) -> str:
        reg = self.layout.regraded_test_output(task_id)
        if reg.exists():
            return reg.read_text(errors="replace")
        local = self.layout.task_result(task_id)
        return str(json.loads(local.read_text()).get("test_output") or "") if local.exists() else ""

    def trace(self, task_id: str) -> TraceSummary | None:
        p = self.layout.trace(task_id)
        return TraceSummary.from_file(p) if p.exists() else None

    def facts(self, task_id: str) -> dict:
        row, task, tr = self.rows[task_id], self.tasks[task_id], self.trace(task_id)
        grade = self.regraded.get(task_id) or row
        patch = self.patch(task_id)
        agent, ref = diff_files(patch), diff_files(task.get("patch", ""))
        error = row.get("error") or ""
        calls = int(float(row.get("tool_calls") or 0))
        cap = self.analysis.call_cap()
        return {
            "resolved": as_bool(grade.get("resolved")),
            "grade_source": "regraded" if task_id in self.regraded else "run",
            "test_exit_code": grade.get("test_exit_code"),
            "tool_calls": calls,
            "call_cap": cap,
            "near_cap_margin": C.NEAR_CAP_MARGIN,
            "hit_call_cap": calls >= cap,
            "duration_seconds": round(float(row.get("duration_seconds") or 0)),
            "timeout": bool(re.search(UC.TIMEOUT_ERROR_PATTERN, error, re.I)),
            "error": error,
            "patch_chars": len(patch),
            "empty_patch": not patch.strip(),
            "submitted": bool(tr and tr.submitted),
            "first_edit_call": tr.first_edit_call if tr else None,
            "first_edit_seconds": round(tr.first_edit_seconds) if tr and tr.first_edit_seconds is not None else None,
            "skills_loaded": tr.skills_loaded if tr else [],
            "skill_script_calls": tr.skill_script_calls if tr else 0,
            "graph_calls": tr.graph_calls if tr else 0,
            "repro_gates": tr.repro_gates if tr else [],
            "no_repro": bool(tr and tr.no_repro),
            "p2p_new_failures": tr.p2p_new_failures if tr else [],
            "candidates_tried": tr.candidates if tr else [],
            "picked_candidate": tr.picked if tr else None,
            "issue_probe": tr.issue_probe if tr else None,
            "issue_probe_first_call": bool(tr and tr.probe_first),
            "issue_probe_after_edit": tr.probe_after if tr else None,
            "tool_error_categories": tr.error_categories if tr else {},
            "malformed_calls": tr.malformed_calls if tr else {},
            "edits": tr.edits if tr else {},
            "first_successful_edit_call": tr.first_successful_edit_call if tr else None,
            "wasted_calls": tr.wasted_calls if tr else 0,
            "repeat_submits": max(0, tr.submits - 1) if tr else 0,
            "seconds_after_first_submit": round(tr.seconds_after_first_submit) if tr and tr.seconds_after_first_submit is not None else None,
            "pytest_calls": len(tr.pytest_calls) if tr else 0,
            "tested_after_last_edit": tr.tested_after_last_edit if tr else False,
            "pytest_could_not_run": tr.pytest_could_not_run if tr else 0,
            "tmp_runs_before_first_edit": tr.tmp_runs_before_first_edit if tr else 0,
            "before_after_diffs": tr.before_after_diffs if tr else 0,
            "long_turns": tr.long_turns if tr else 0,
            "max_prompt_tokens": tr.max_prompt_tokens if tr else 0,
            "pytest_exits_seen": tr.pytest_exits_seen if tr else [],
            "saw_failing_tests": bool(tr and tr.saw_failing_tests),
            "tmp_checks": tr.tmp_checks if tr else 0,
            "checks_after_first_edit": self.checks_after_first_edit(tr),
            "text_turns": tr.text_turns if tr else 0,
            "fixloop_calls": dict(tr.fixloop_counts) if tr else {},
            "case_fail_before_edit": bool(tr and tr.case_fail_before_edit),
            "empty_error_outputs": tr.empty_error_outputs if tr else 0,
            "next_lines": [{"call": i + 1, "next": short(text, C.NEXT_FACT_CHARS), "obeyed": ok}
                           for i, text, ok in tr.next_lines] if tr else [],
            "seconds_after_first_pass": tr.seconds_after_first_pass if tr else None,
            "agent_files": agent,
            "reference_files": ref,
            "missed_files": sorted(set(ref) - set(agent)),
            "extra_files": sorted(set(agent) - set(ref)),
            "leaks": tr.leaks if tr else [],
        }

    @staticmethod
    def checks_after_first_edit(tr: TraceSummary | None) -> int:
        """pytest runs and /tmp check scripts after the first edit (checks before any edit do not verify a change)."""
        if not tr or tr.first_edit_call is None:
            return 0
        return sum(1 for i, c in enumerate(tr.calls, 1) if i > tr.first_edit_call and c["name"] == "run_command"
                   and ("pytest" in str(c["args"]) or re.search(UC.TMP_CHECK_PATTERN, str(c["args"]))))

    def timeline(self, task_id: str) -> str:
        """Numbered steps: one per tool call, one per model reply without a tool call (replies grouped by elapsed_s)."""
        p = self.layout.trace(task_id)
        if not p.exists():
            return "_(no trace)_"
        steps = json.loads(p.read_text()).get("steps", [])
        groups: list[tuple[object, list[dict]]] = []
        for i, s in enumerate(steps):
            if s.get("source") != "agent":
                continue
            key = (s.get("extra") or {}).get("elapsed_s", f"step{i}")
            if groups and groups[-1][0] == key:
                groups[-1][1].append(s)
            else:
                groups.append((key, [s]))
        blocks, n = [], 0
        for key, group in groups:
            t = f"t={key:.0f}s" if isinstance(key, int | float) else ""
            thought = " ".join((s.get("message") or "").strip() for s in group if not s.get("tool_calls")
                               and (s.get("extra") or {}).get("event_type") != "final")
            calls = [s for s in group if s.get("tool_calls")]
            final = next((s for s in group if (s.get("extra") or {}).get("event_type") == "final"), None)
            for s in calls:
                own = (s.get("message") or "").strip()
                text = " ".join(x for x in (thought, own) if x)
                for tc in s["tool_calls"]:
                    n += 1
                    blocks.append(
                        f"**Step {n}** ({t}) `{tc.get('function_name')}` {short(tc.get('arguments') or {}, C.ARGS_CHARS)}\n"
                        + (f"- thought: {short(text, C.THOUGHT_CHARS)}\n" if text else "")
                        + f"- output: {parse_observation(s.get('observation'), C.OUTPUT_CHARS)}")
                thought = ""
            if not calls and thought and final is None:
                n += 1
                blocks.append(f"**Step {n}** ({t}) reply without a tool call: {short(thought, C.THOUGHT_CHARS)}")
            if final is not None:
                blocks.append(f"**Final answer** ({t}): {short(final.get('message') or '', C.THOUGHT_CHARS)}")
        return self._fit(blocks)

    @staticmethod
    def _fit(blocks: list[str]) -> str:
        if sum(len(b) for b in blocks) <= C.TIMELINE_CHARS:
            return "\n\n".join(blocks)
        head, tail_, budget = [], [], C.TIMELINE_CHARS // 2
        for b in blocks:
            if sum(map(len, head)) + len(b) > budget:
                break
            head.append(b)
        for b in reversed(blocks[len(head):]):
            if sum(map(len, tail_)) + len(b) > budget:
                break
            tail_.insert(0, b)
        omitted = len(blocks) - len(head) - len(tail_)
        return "\n\n".join([*head, f"… [{omitted} steps omitted to fit] …", *tail_])

    def build(self, task_id: str) -> Dossier:
        task, facts = self.tasks[task_id], self.facts(task_id)
        text = "\n\n".join([
            f"# Task {task_id} ({task.get('repo', '')})",
            "## Facts (measured by code; authoritative)\n" + fenced(json.dumps(facts, indent=1), "json"),
            "## Problem statement (what the agent saw)\n" + fenced(cut(task.get("problem_statement", ""),
                                                                       C.STATEMENT_CHARS, "statement")),
            "## Agent timeline\n" + self.timeline(task_id),
            "## Agent patch\n" + fenced(cut(self.patch(task_id), C.AGENT_PATCH_CHARS, "agent patch"), "diff"),
            "## Reference patch (one valid fix; the agent never saw it)\n"
            + fenced(cut(task.get("patch", ""), C.REFERENCE_PATCH_CHARS, "reference patch"), "diff"),
            "## Hidden tests (applied at grading; the agent never saw them)\n"
            + fenced(cut(task.get("test_patch", ""), C.TEST_PATCH_CHARS, "test patch"), "diff"),
            f"## Hidden test output on the agent's patch (grade: {facts['grade_source']})\n"
            + fenced(tail(self.test_output(task_id), C.TEST_OUTPUT_TAIL_CHARS)),
        ])
        return Dossier(task_id, text, facts)


# ---- the judge ------------------------------------------------------------------------------------------------------
class TraceJudge:
    """Runs `claude -p` once per dossier, validates and caches the judgement."""

    def __init__(self, binary: Path | None = None, model: str = C.DEFAULT_MODEL, escalate: str | None = None,
                 jobs: int = 1, force: bool = False, dry_run: bool = False) -> None:
        leaked = [k for k in C.FORBIDDEN_ENV if k in os.environ]
        if leaked:
            raise RuntimeError(f"{', '.join(leaked)} is set: unset it (the judge must use the subscription login)")
        self.model, self.escalate, self.jobs, self.force, self.dry_run = model, escalate, jobs, force, dry_run
        self.binary = None if dry_run else Path(binary or find_claude_binary())
        self.workdir = Path(tempfile.mkdtemp(prefix="llm_judge_"))     # outside the repo: no CLAUDE.md / memory
        self.prompt_file = self.workdir / "judge_system_prompt.md"
        self.prompt_file.write_text(system_prompt())

    def command(self, model: str) -> list[str]:
        cmd = [str(self.binary), "-p", "--model", model, "--output-format", "json",
               "--json-schema", json.dumps(json_schema()), "--tools", "", "--system-prompt-file", str(self.prompt_file),
               "--no-session-persistence"]
        assert not set(cmd) & set(C.FORBIDDEN_FLAGS)
        return cmd

    @staticmethod
    def validate(j: object) -> str | None:
        """Why a judgement is invalid (None when valid)."""
        if not isinstance(j, dict):
            return "judgement is not a JSON object"
        missing = [k for k in json_schema()["required"] if k not in j]
        if missing:
            return f"missing fields: {missing}"
        bad = [lid for lid in [j["primary"], *j["secondary"]] if lid not in LABELS]
        if bad:
            return f"labels not in the codebook: {bad}"
        if j["confidence"] not in CONFIDENCE or j["fixable_by"] not in FIX_TYPES:
            return "confidence or fixable_by out of range"
        return None

    def call(self, dossier: Dossier, model: str) -> dict:
        """One judgement: {judgement, error, cost_usd}."""
        last = "not run"
        for attempt in range(C.RETRIES + 1):
            try:
                r = subprocess.run(self.command(model), input=dossier.text, capture_output=True, text=True,
                                   timeout=C.CALL_TIMEOUT_SECONDS, env=child_env(os.environ), cwd=self.workdir)
                envelope = json.loads(r.stdout) if r.stdout.strip() else {}
                if r.returncode != 0 or envelope.get("is_error"):
                    last = f"claude exited {r.returncode}: {short(envelope.get('result') or r.stderr, 300)}"
                else:
                    j = envelope.get("structured_output")
                    if j is None:          # older CLIs put the JSON in the text result
                        j = json.loads(re.sub(r"^```(?:json)?|```$", "", (envelope.get("result") or "").strip()))
                    err = self.validate(j)
                    return {"judgement": None if err else j, "error": err, "cost_usd": envelope.get("total_cost_usd")}
            except (subprocess.TimeoutExpired, json.JSONDecodeError) as e:
                last = f"{type(e).__name__}: {short(str(e), 300)}"
            if attempt < C.RETRIES:
                time.sleep(C.RETRY_BACKOFF_SECONDS)
        return {"judgement": None, "error": last, "cost_usd": None}

    def judge_one(self, dossier: Dossier, run: Path) -> dict:
        def record(model: str) -> dict:
            res = self.call(dossier, model)
            conflicts = fact_conflicts(res["judgement"], dossier.facts) if res["judgement"] else []
            return {"task_id": dossier.task_id, "run": str(run), "model": model, "judged_at": now(),
                    "codebook_version": codebook_version(), "input_hash": dossier.input_hash,
                    "judgement": res["judgement"], "conflicts": conflicts, "error": res["error"],
                    "cost_usd": res["cost_usd"], "escalated_from": None, "facts": dossier.facts}

        out = record(self.model)
        weak = out["judgement"] and (out["judgement"]["confidence"] == "low" or out["conflicts"])
        if self.escalate and weak:
            second = record(self.escalate)
            if second["judgement"]:
                second["escalated_from"] = {k: out[k] for k in ("model", "judgement", "conflicts")}
                out = second
        return out

    def judge_run(self, builder: DossierBuilder, ids: list[str] | None = None) -> list[dict]:
        out_dir = builder.run / C.ANALYSIS_SUBDIR / C.JUDGE_SUBDIR
        out_dir.mkdir(parents=True, exist_ok=True)
        ids = ids or builder.task_ids()

        def one(task_id: str) -> dict:
            dossier = builder.build(task_id)
            if self.dry_run:
                (out_dir / f"{task_id}.dossier.md").write_text(dossier.text)
                return {"task_id": task_id, "dry_run": True, "dossier_chars": len(dossier.text)}
            path = out_dir / f"{task_id}.json"
            if path.exists() and not self.force:
                cached = json.loads(path.read_text())
                if (cached.get("codebook_version") == codebook_version() and cached.get("input_hash")
                        == dossier.input_hash and not cached.get("error")):
                    return {**cached, "cached": True}
            result = self.judge_one(dossier, builder.run)
            path.write_text(json.dumps(result, indent=1))
            return result

        with ThreadPoolExecutor(max_workers=max(1, self.jobs)) as pool:
            return list(pool.map(one, ids))


# ---- reports --------------------------------------------------------------------------------------------------------
def _table(header: tuple[str, ...], rows: list[tuple]) -> str:
    return "\n".join(["| " + " | ".join(header) + " |", "|" + "---|" * len(header),
                      *["| " + " | ".join(str(c) for c in r) + " |" for r in rows]])


def _ordered(counter: Counter, order: list[str] | tuple[str, ...]) -> list[tuple[str, int]]:
    order = list(dict.fromkeys(order))                 # phases repeat once per label
    return [(k, counter[k]) for k in order if counter[k]] + [(k, v) for k, v in counter.items() if k not in order]


class JudgeReport:
    """Aggregates a run's judgements into analysis/failure_modes.md; compares two runs (or merged sets of runs)."""

    def __init__(self, run: Path) -> None:
        self.layout = RunLayout.of(run)
        self.run = self.layout.run
        self.dir = self.run / C.ANALYSIS_SUBDIR / C.JUDGE_SUBDIR

    def results(self) -> dict[str, dict]:
        files = sorted(self.dir.glob("*.json")) if self.dir.exists() else []
        return {r["task_id"]: r for r in (json.loads(f.read_text()) for f in files)}

    def write(self) -> str:
        results = self.results()
        total = len(RunAnalysis(self.run).rows())
        ok = {t: r for t, r in results.items() if r.get("judgement")}
        failed = {t: r for t, r in ok.items() if not r["facts"]["resolved"]}
        primary = Counter(r["judgement"]["primary"] for r in failed.values())
        phase = Counter(LABELS[r["judgement"]["primary"]].phase for r in failed.values())
        fix = Counter(r["judgement"]["fixable_by"] for r in failed.values())
        secondary = Counter(s for r in failed.values() for s in r["judgement"]["secondary"])
        resolved = Counter(r["judgement"]["primary"] for t, r in ok.items() if t not in failed)
        conflicts = sum(bool(r["conflicts"]) for r in ok.values())
        per_task = [(t, r["facts"]["resolved"], r["judgement"]["primary"], ", ".join(r["judgement"]["secondary"]) or "-",
                     r["judgement"]["fixable_by"], r["judgement"]["confidence"], len(r["conflicts"]) or "",
                     short(r["judgement"]["summary"], 220).replace("|", "/")) for t, r in ok.items()]
        errors = [(t, short(r.get("error") or "", 200).replace("|", "/")) for t, r in results.items() if not r.get("judgement")]
        md = "\n\n".join([
            f"# Failure modes: {self.run.name}",
            f"Judged {len(ok)}/{total} tasks ({len(failed)} unresolved). Models: "
            f"{', '.join(sorted({r['model'] for r in ok.values()})) or '-'}. Codebook {codebook_version()}. "
            f"Errors: {len(errors)}. Tasks with fact conflicts: {conflicts}.",
            "## Primary label (unresolved tasks)\n" + _table(("label", "count"), _ordered(primary, label_ids())),
            "## By phase\n" + _table(("phase", "count"), _ordered(phase, [LABELS[i].phase for i in label_ids()])),
            "## By fixable_by\n" + _table(("fixable_by", "count"), _ordered(fix, FIX_TYPES)),
            "## Secondary labels (unresolved tasks)\n" + _table(("label", "count"), _ordered(secondary, label_ids())),
            "## Resolved tasks\n" + _table(("label", "count"), _ordered(resolved, sorted(RESOLVED_LABELS))),
            "## Per task\n" + _table(("task", "resolved", "primary", "secondary", "fixable_by", "confidence",
                                      "conflicts", "summary"), per_task),
            *(["## Errors\n" + _table(("task", "error"), errors)] if errors else []),
        ]) + "\n"
        (self.run / C.ANALYSIS_SUBDIR / C.REPORT_NAME).write_text(md)
        return md

    @staticmethod
    def compare(runs_a: list[Path], runs_b: list[Path]) -> str:
        def side(runs: list[Path]) -> dict[str, dict]:
            merged: dict[str, dict] = {}
            for run in runs:
                merged.update({t: r for t, r in JudgeReport(run).results().items() if r.get("judgement")})
            return merged

        a, b = side(runs_a), side(runs_b)
        common = [t for t in a if t in b]

        def counts(res: dict[str, dict], key) -> Counter:
            return Counter(key(res[t]) for t in common)

        def delta_table(name: str, key, order) -> str:
            ca, cb = counts(a, key), counts(b, key)
            rows = [(k, ca[k], cb[k], f"{cb[k] - ca[k]:+d}" if cb[k] != ca[k] else "0")
                    for k in dict.fromkeys([*order, *ca, *cb]) if ca[k] or cb[k]]
            return f"## {name}\n" + _table((name, "A", "B", "delta"), rows)

        names = lambda runs: "+".join(Path(r).name for r in runs)  # noqa: E731
        changed = [(t, a[t]["judgement"]["primary"], b[t]["judgement"]["primary"]) for t in common
                   if a[t]["judgement"]["primary"] != b[t]["judgement"]["primary"]]
        return "\n\n".join([
            f"# Failure-mode compare: A={names(runs_a)} B={names(runs_b)} ({len(common)} common tasks)",
            delta_table("primary", lambda r: r["judgement"]["primary"], label_ids()),
            delta_table("phase", lambda r: LABELS[r["judgement"]["primary"]].phase, [LABELS[i].phase for i in label_ids()]),
            delta_table("fixable_by", lambda r: r["judgement"]["fixable_by"], FIX_TYPES),
            "## Tasks whose primary label changed\n" + _table(("task", "A", "B"), changed),
        ]) + "\n"


class SeedEval:
    """Agreement between the judge and hand-made seed labels (experiments/judge_results/seed_labels.jsonl)."""

    def __init__(self, seed_file: Path = C.SEED_LABELS_FILE, root: Path = REPO_ROOT) -> None:
        self.seed_file, self.root = Path(seed_file), root

    def evaluate(self) -> dict:
        seeds = [json.loads(line) for line in self.seed_file.read_text().splitlines() if line.strip()]
        pairs = []
        for s in seeds:
            run = Path(s["run"]) if Path(s["run"]).is_absolute() else self.root / s["run"]
            f = RunLayout.of(run).run / C.ANALYSIS_SUBDIR / C.JUDGE_SUBDIR / f"{s['task_id']}.json"
            j = json.loads(f.read_text()).get("judgement") if f.exists() else None
            if j:
                pairs.append((s, j))
        n = len(pairs)

        def rate(pred) -> float:
            return round(sum(pred(s, j) for s, j in pairs) / n, 3) if n else 0.0

        def jaccard(a: set, b: set) -> float:
            return 1.0 if not a and not b else len(a & b) / len(a | b)

        return {
            "seeds": len(seeds), "n": n,
            "primary_agreement": rate(lambda s, j: s["primary"] == j["primary"]),
            "phase_agreement": rate(lambda s, j: LABELS[s["primary"]].phase == LABELS[j["primary"]].phase),
            "fixable_agreement": rate(lambda s, j: s.get("fixable_by") == j["fixable_by"]),
            "secondary_overlap": round(sum(jaccard(set(s.get("secondary", [])), set(j["secondary"]))
                                           for s, j in pairs) / n, 3) if n else 0.0,
            "reviewed": sum(bool(s.get("reviewed")) for s, _ in pairs),
            "disagreements": [{"run": s["run"], "task_id": s["task_id"], "seed": s["primary"], "judge": j["primary"]}
                              for s, j in pairs if s["primary"] != j["primary"]],
        }

    def render(self) -> str:
        r = self.evaluate()
        pct = lambda x: f"{x:.0%}"  # noqa: E731
        lines = [f"Seed agreement ({self.seed_file.name}): {r['n']}/{r['seeds']} seeds judged, "
                 f"{r['reviewed']} reviewed by a human",
                 f"  primary label   {pct(r['primary_agreement'])}",
                 f"  phase           {pct(r['phase_agreement'])}",
                 f"  fixable_by      {pct(r['fixable_agreement'])}",
                 f"  secondary (Jaccard) {r['secondary_overlap']:.2f}"]
        lines += [f"  differs: {d['task_id']}: seed {d['seed']} vs judge {d['judge']}" for d in r["disagreements"]]
        return "\n".join(lines)


# ---- CLI ----------------------------------------------------------------------------------------------------------
def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("runs", nargs="*", type=Path, help="run folders to judge")
    ap.add_argument("--source", choices=sorted(TASK_SOURCES), default="all", help="where task data comes from")
    ap.add_argument("--tasks", help="comma-separated ids, or a file with one id per line")
    ap.add_argument("--model", default=C.DEFAULT_MODEL)
    ap.add_argument("--escalate", nargs="?", const=C.ESCALATE_MODEL, help=f"re-judge weak results (default {C.ESCALATE_MODEL})")
    ap.add_argument("--jobs", type=int, default=C.DEFAULT_JOBS)
    ap.add_argument("--force", action="store_true", help="ignore cached judgements")
    ap.add_argument("--dry-run", action="store_true", help="write dossiers only; no Claude call")
    ap.add_argument("--compare", nargs=2, metavar=("A", "B"), help="compare failure modes (each side: run[,run...])")
    ap.add_argument("--eval-seed", nargs="?", const=C.SEED_LABELS_FILE, type=Path, help="judge vs seed labels")
    args = ap.parse_args()

    if args.compare:
        side = lambda arg: [Path(p) for p in arg.split(",")]  # noqa: E731
        print(JudgeReport.compare(side(args.compare[0]), side(args.compare[1])))
        return 0
    if args.eval_seed:
        print(SeedEval(args.eval_seed).render())
        return 0
    if not args.runs:
        ap.print_help()
        return 2

    tasks = load_tasks(TASK_SOURCES[args.source])
    ids = None
    if args.tasks:
        ids = read_id_file(Path(args.tasks)) if Path(args.tasks).is_file() else args.tasks.split(",")
    judge = TraceJudge(model=args.model, escalate=args.escalate, jobs=args.jobs, force=args.force, dry_run=args.dry_run)
    for run in args.runs:
        builder = DossierBuilder(run, tasks)
        todo = ids or builder.task_ids()
        print(f"== {builder.run.name}: {len(todo)} tasks" + (" (dry run)" if args.dry_run else ""), flush=True)
        for r in judge.judge_run(builder, todo):
            if r.get("dry_run"):
                print(f"  {r['task_id']}: dossier {r['dossier_chars']} chars")
            elif r.get("judgement"):
                j = r["judgement"]
                print(f"  {r['task_id']}: {j['primary']} ({j['confidence']}, {r['model']})"
                      + (" cached" if r.get("cached") else "") + (f" CONFLICT {r['conflicts']}" if r["conflicts"] else ""))
            else:
                print(f"  {r['task_id']}: ERROR {r['error']}")
        if not args.dry_run:
            JudgeReport(run).write()
            print(f"  report: {builder.run / C.ANALYSIS_SUBDIR / C.REPORT_NAME}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
