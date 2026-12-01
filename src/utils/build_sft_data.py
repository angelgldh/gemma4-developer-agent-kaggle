"""Build the LoRA training set: solved 31B trajectories rebuilt as chat examples in the v10 setting.

For every Kaggle 31B run folder with a local Docker grade (`<run>/regraded/summary.csv`) and traces
(`<run>/results/traces/trace_<id>.json`), each SOLVED task becomes one example:
- system = the target bundle's prompt (v10, `utils.constants.LORA_TARGET_BUNDLE`) with `{problem_description}` and
  `{hints?}` filled as the harness does (public hints only);
- user = the harness's first message from the trace, with the budget lines rewritten to the target's caps, the code
  tools section added when the target declares the graph tools, and any teacher hint replaced by the public hint;
- then one assistant message per model reply (its text as `reasoning_content`, its tool call) and the tool result.
Each example ends at the first context compaction (the model saw only that prefix) or right after the first
successful submit_patch (followed by "Done"). Dropped: trajectories that call a tool the target does not declare,
OOD-45 runs, held-out tasks, and teacher-run trajectories whose text cites the hint ("hint" or a hidden test name).
At most LORA_MAX_PER_TASK examples per task, shortest first.

Output: data/lora/sft.jsonl (one example per line) and data/lora/sft_stats.json.

Usage (.venv):
    python src/utils/build_sft_data.py                                   # every graded run under data/runs
    python src/utils/build_sft_data.py --teacher-runs data/runs/teacher/runs/v10t \
        --heldout experiments/task_sets/lora_heldout10.txt
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path

import yaml

from common.constants import DATA_DIR, PUBLIC_TASKS_FILE, REGRADED_SUBDIR
from common.repo_utils import as_bool, eval_section, read_id_file
from utils import constants as C
from utils.analyze_run import TraceSummary
from utils.teacher_hints import HintBuilder

GRAPH_TOOLS = ("get_code_neighbors", "search_similar_code", "get_code_subgraph")


class _IncludeLoader(yaml.SafeLoader):
    """agent.yaml uses `!include`; only the tool list is needed here."""


_IncludeLoader.add_constructor("!include", lambda loader, node: None)


class SftBuilder:
    """Turns solved trajectories into chat examples for one target bundle."""

    def __init__(self, target_bundle: Path = C.LORA_TARGET_BUNDLE, tasks_file: Path = PUBLIC_TASKS_FILE,
                 heldout: set[str] | None = None, max_per_task: int = C.LORA_MAX_PER_TASK) -> None:
        self.system_template = (target_bundle / "prompts" / "system.md").read_text()
        agent = yaml.load((target_bundle / "agent.yaml").read_text(), Loader=_IncludeLoader)
        self.tools = set(agent.get("tools") or [])
        self.budget = eval_section(yaml.safe_load((target_bundle / "eval_config.yaml").read_text()))
        self.tasks = {t["instance_id"]: t for t in map(json.loads, Path(tasks_file).read_text().splitlines()) if t}
        self.heldout = heldout or set()
        self.max_per_task = max_per_task
        self.hints = HintBuilder()
        self.dropped: Counter = Counter()

    # ---- messages ----------------------------------------------------------------------------------------------
    def system_message(self, task: dict) -> str:
        return (self.system_template.replace("{problem_description}", task.get("problem_statement") or "")
                .replace("{hints?}", (task.get("hints_text") or "").strip()))

    def user_message(self, raw: str, task: dict) -> str:
        public = (task.get("hints_text") or "").strip()
        text = re.sub(C.HINTS_SECTION_PATTERN, f"\n## Hints:\n{public}\n" if public else "", raw, flags=re.S)
        for key, pattern in C.BUDGET_LINE_PATTERNS.items():
            if self.budget.get(key) is not None:
                text = re.sub(pattern, C.BUDGET_LINE_TEMPLATES[key].format(self.budget[key]), text)
        if (self.tools & set(GRAPH_TOOLS) and C.CODE_TOOLS_SECTION_HEADER not in text
                and C.WORKSPACE_LAYOUT_HEADER in text):
            text = text.replace(C.WORKSPACE_LAYOUT_HEADER, C.CODE_TOOLS_SECTION + C.WORKSPACE_LAYOUT_HEADER, 1)
        return text

    @staticmethod
    def _submitted(obs: dict | None) -> bool:
        try:
            return int(json.loads((obs or {}).get("content") or "{}").get("patch_size") or 0) > 0
        except (ValueError, AttributeError, TypeError):
            return False

    def example(self, trace_file: Path, task: dict, teacher: bool) -> dict | None:
        steps = json.loads(trace_file.read_text()).get("steps", [])
        first_user = next((s.get("message") or "" for s in steps if s.get("source") == "user"), None)
        if first_user is None:
            return self._drop("no first message")
        if any((s.get("extra") or {}).get("event_type") == "continuation_nudge" for s in steps):
            return self._drop("continuation nudge")
        compacted_at = min(TraceSummary.from_file(trace_file).compaction_times, default=None)
        msgs = [{"role": "system", "content": self.system_message(task)},
                {"role": "user", "content": self.user_message(first_user, task)}]
        n_calls, cut, texts = 0, "end", []
        for s in steps:
            if s.get("source") != "agent":
                continue
            extra = s.get("extra") or {}
            if compacted_at is not None and (extra.get("elapsed_s") or 0) >= compacted_at:
                cut = "compaction"
                break
            calls = s.get("tool_calls") or []
            if not calls:
                if extra.get("event_type") == "final":
                    msgs.append({"role": "assistant", "content": s.get("message") or ""})
                    cut = "final"
                    break
                return self._drop("text-only turn")
            tc = calls[0]
            if tc.get("function_name") not in self.tools:
                return self._drop("tool outside the target")
            texts.append(s.get("message") or "")
            msgs.append({"role": "assistant", "content": "", "reasoning_content": s.get("message") or "",
                         "tool_calls": [{"id": tc.get("tool_call_id"), "type": "function",
                                         "function": {"name": tc.get("function_name"),
                                                      "arguments": tc.get("arguments") or {}}}]})
            obs = s.get("observation") or {}
            msgs.append({"role": "tool", "tool_call_id": tc.get("tool_call_id"), "name": tc.get("function_name"),
                         "content": obs.get("content") if isinstance(obs, dict) else str(obs)})
            n_calls += 1
            if tc.get("function_name") == C.SUBMIT_TOOL and self._submitted(obs):
                msgs.append({"role": "assistant", "content": "Done"})
                cut = "submit"
                break
        if teacher and self._cites_hint(texts, task):
            return self._drop("teacher trajectory cites the hint")
        if n_calls == 0:
            return self._drop("no calls before the cut")
        return {"task": task["instance_id"], "run": trace_file.parents[2].name, "teacher": teacher,
                "n_calls": n_calls, "cut": cut, "messages": msgs}

    def _cites_hint(self, texts: list[str], task: dict) -> bool:
        statement = task.get("problem_statement") or ""
        names = {t.split("::")[-1] for t in self.hints.added_tests(task)} - {n for n in re.findall(r"test_\w+", statement)}
        joined = "\n".join(texts)
        return bool(re.search(C.TEACHER_HINT_WORD_PATTERN, joined)) or any(n in joined for n in names)

    def _drop(self, reason: str) -> None:
        self.dropped[reason] += 1
        return None

    # ---- runs --------------------------------------------------------------------------------------------------
    @staticmethod
    def solved(run: Path) -> list[str]:
        with open(run / REGRADED_SUBDIR / "summary.csv") as f:
            return [r["instance_id"] for r in csv.DictReader(f) if as_bool(r.get("resolved"))]

    def build(self, runs: list[Path], teacher_runs: set[str] | None = None) -> list[dict]:
        teacher_runs = teacher_runs or set()
        by_task: dict[str, list[dict]] = {}
        for run in runs:
            if re.search(C.LORA_EXCLUDED_RUN_PATTERN, str(run)):
                continue
            for tid in self.solved(run):
                trace = run / "results" / "traces" / f"trace_{tid}.json"
                if tid in self.heldout or tid not in self.tasks or not trace.exists():
                    continue
                ex = self.example(trace, self.tasks[tid], teacher=run.name in teacher_runs)
                if ex:
                    by_task.setdefault(tid, []).append(ex)
        out = []
        for tid in sorted(by_task):
            out += sorted(by_task[tid], key=lambda e: (e["n_calls"], e["run"]))[: self.max_per_task]
        return out


def discover_runs(root: Path) -> list[Path]:
    """Run folders under root that have a Docker grade and traces."""
    return sorted(p.parent.parent for p in root.rglob(f"{REGRADED_SUBDIR}/summary.csv")
                  if (p.parent.parent / "results" / "traces").is_dir())


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--runs", nargs="*", type=Path, help="run folders (default: every graded run under data/runs)")
    ap.add_argument("--teacher-runs", nargs="*", type=Path, default=[], help="teacher (hinted) run folders")
    ap.add_argument("--heldout", type=Path, help="file of task ids never trained on (the evaluation set)")
    ap.add_argument("--out", type=Path, default=C.LORA_DATA_DIR)
    args = ap.parse_args()
    runs = list(args.runs or [r for root in C.LORA_RUN_ROOTS for r in discover_runs(DATA_DIR / root)])
    runs += [r for r in args.teacher_runs if r not in runs]
    builder = SftBuilder(heldout=set(read_id_file(args.heldout)) if args.heldout else None)
    examples = builder.build(runs, teacher_runs={r.name for r in args.teacher_runs})
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / C.LORA_SFT_FILE).write_text("".join(json.dumps(e) + "\n" for e in examples))
    stats = {"examples": len(examples), "tasks": len({e["task"] for e in examples}),
             "teacher_examples": sum(e["teacher"] for e in examples),
             "cuts": Counter(e["cut"] for e in examples), "per_run": Counter(e["run"] for e in examples),
             "dropped": builder.dropped, "runs": [str(r) for r in runs]}
    (args.out / "sft_stats.json").write_text(json.dumps(stats, indent=2))
    print(json.dumps({k: v for k, v in stats.items() if k != "runs"}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
