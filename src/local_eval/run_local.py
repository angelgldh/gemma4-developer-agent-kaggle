"""Run an agent bundle locally on a Mac against a local model server (Ollama), with the official harness.

Mirrors the official getting-started notebook's EvalConfig (budgets from the bundle's eval_config.yaml,
context cache + compaction settings, submission limits), but serves the model from Ollama's OpenAI-compatible
endpoint instead of vLLM. Everything a run produces lands in one folder for later analysis:

  data/local_eval/runs/<run_name>/
    bundle/                  exact copy of the bundle that ran (model alias rewritten if --model-alias is used)
    run_info.json            git commit, bundle sha256s, model, server version, settings, task ids
    summary.csv              one row per task, rewritten after every task
    task_results/<id>.json   full TaskResult per task (patch, test output, metrics, errors) + <id>.wheels.json
    patches/<id>.patch
    results/                 the harness's own artifacts (traces/, logs/, ...)

Usage (harness venv, from repo root):
    data/local_eval/venv/bin/python src/local_eval/run_local.py \
        --bundle submission --model-alias gemma-4-e4b-it-qat-w4a16-ct --ollama-model gemma4:e4b-it-qat \
        --tasks experiments/task_sets/dev12.txt --run-name v2_e4b_dev12_r2 --max-time-minutes 12

Sandbox: --sandbox docker (default) runs every task in the scorer's image (swebench-sandbox:latest, built by
src/local_eval/setup.sh) through Colima, with a curated per-task wheel set (src/local_eval/wheelsets.py).
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import yaml

from common.constants import SUBMISSION_DIR
from common.repo_utils import eval_section, find_eval_config, git_state, now, sha256s
from local_eval import constants as C
from local_eval.run_recorder import RunRecorder, to_jsonable
from local_eval.session import DOCKER, AgentSettings, HarnessSession
from local_eval.task_source import SOURCES, get_source

SUMMARY_FIELDS = ["instance_id", "repo", "resolved", "test_exit_code", "tool_calls", "duration_seconds", "patch_chars",
                  "error"]
RESULT_FIELDS = ("resolved", "test_exit_code", "tool_calls", "duration_seconds", "error")   # copied from TaskResult
MODEL_LINE = re.compile(r"(?m)^(\s*model:\s*)(\S+).*$")


class AgentRun:
    """One local agent run: checks the server and tasks, copies the bundle, then runs and records every task."""

    def __init__(self, args: argparse.Namespace) -> None:
        self.args = args
        self.source = get_source(args.source)
        self.rec: RunRecorder | None = None

    @property
    def bundle(self) -> Path:
        return self.rec.run_dir / "bundle"

    def prepare_bundle(self) -> str:
        """Copy the bundle, optionally retarget the model alias, validate like the scorer. Returns the alias."""
        from adk_submission import validate_directory
        from swegemma.config import build_submission_limits
        shutil.copytree(Path(self.args.bundle).resolve(), self.bundle)
        yamls = list(self.bundle.rglob("*.y*ml"))
        if self.args.model_alias:
            for y in yamls:
                y.write_text(MODEL_LINE.sub(rf"\g<1>{self.args.model_alias}", y.read_text()))
        validate_directory(self.bundle, limits=build_submission_limits()[0])
        declared = sorted({m.group(2) for y in yamls for m in MODEL_LINE.finditer(y.read_text())})
        if len(declared) != 1:
            raise ValueError(f"expected one model alias, found {declared}")
        return declared[0]

    def eval_section(self) -> dict:
        path = find_eval_config(self.bundle)
        return eval_section(yaml.safe_load(path.read_text())) if path else {}

    def model_registry(self, alias: str):
        from swegemma.cli import _build_cli_model_registry
        models_yaml = self.rec.run_dir / "models.yaml"
        models_yaml.write_text(yaml.safe_dump({"models": {alias: {
            "path": f"{C.LITELLM_PROVIDER_PREFIX}{self.args.ollama_model}", "api_base": self.args.api_base,
            "api_key": C.OLLAMA_API_KEY}}}))
        return _build_cli_model_registry(submission_dir=self.bundle, models_yaml_path=models_yaml)

    def server_version(self) -> str:
        url = self.args.api_base.replace("/v1", "") + C.OLLAMA_VERSION_PATH
        return json.load(urllib.request.urlopen(url, timeout=5)).get("version")

    def run(self) -> int:
        import litellm
        litellm.drop_params = True
        # cheap checks first, so a failed start leaves no run folder behind
        try:
            server = self.server_version()
        except Exception as exc:
            print(f"Model server not reachable at {self.args.api_base}: {exc}")
            return 1
        tasks = self.source.load_tasks(self.args.tasks)
        self.rec = RunRecorder.create(C.RUNS_DIR / self.args.run_name, fields=SUMMARY_FIELDS)
        alias = self.prepare_bundle()
        settings = AgentSettings(self.eval_section(), self.args.max_time_minutes)
        session = HarnessSession.for_agent(self.source, self.rec.run_dir / "results", self.bundle,
                                           self.model_registry(alias), settings, sandbox=self.args.sandbox,
                                           image=self.args.image, keep_containers=self.args.keep_containers)
        self.rec.write_info({
            "run_name": self.args.run_name, "started": now(), **git_state(),
            "bundle_source": str(Path(self.args.bundle).resolve()), "bundle_sha256": sha256s(self.bundle),
            "model_alias": alias, "served_by": f"ollama {server}", "ollama_model": self.args.ollama_model,
            "source": self.source.name, "sandbox": self.args.sandbox,
            "image": self.args.image if session.is_docker else None,
            "eval_section": settings.eval_section, "max_time_minutes_used": settings.time_minutes,
            "task_ids": [t.instance_id for t in tasks],
            "machine": subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True,
                                      text=True).stdout.strip(),
        })
        session.start()
        for i, task in enumerate(tasks, 1):
            self.run_task(session, task, i, len(tasks))
        self.rec.write_info(session.patch_state())
        resolved = sum(bool(r.get("resolved")) for r in self.rec.rows)
        print(f"\nResolved {resolved}/{len(self.rec.rows)}. Run folder: {self.rec.run_dir}")
        return 0

    def run_task(self, session: HarnessSession, task, index: int, total: int) -> None:
        print(f"\n[{index}/{total}] {task.instance_id} ({task.repo})", flush=True)
        row = {"instance_id": task.instance_id, "repo": task.repo}
        t0 = time.time()
        try:
            result = session.run_agent(task, index, total)
            patch = (getattr(result, "agent_patch", "") or "").strip()
            self.rec.save_task(task.instance_id, to_jsonable(result), patch)
            if session.wheels_dir:   # record exactly which wheels this task got
                self.rec.save_task_file(task.instance_id, "wheels.json", session.wheels_dir / "manifest.json")
            row.update({f: getattr(result, f, None) for f in RESULT_FIELDS})
            row["patch_chars"] = len(patch)
        except Exception as exc:
            row.update({"resolved": False, "error": f"{type(exc).__name__}: {exc}", "duration_seconds": time.time() - t0})
        self.rec.add_row(row)
        print("  ->", {k: row.get(k) for k in RESULT_FIELDS}, flush=True)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bundle", default=str(SUBMISSION_DIR), help="agent bundle folder (agent.yaml at root)")
    ap.add_argument("--model-alias", help="rewrite every `model:` in the bundle to this allowed alias (e.g. the E4B alias)")
    ap.add_argument("--ollama-model", default=C.OLLAMA_DEFAULT_MODEL, help="Ollama model tag that serves the alias")
    ap.add_argument("--api-base", default=C.OLLAMA_API_BASE)
    ap.add_argument("--source", default="public", choices=sorted(SOURCES), help="task source (tasks, snapshots, wheels)")
    ap.add_argument("--tasks", nargs="+", required=True, help="task ids, files with one id per line, or 'all'")
    ap.add_argument("--run-name", required=True)
    ap.add_argument("--sandbox", default=DOCKER, choices=[DOCKER, "subprocess"],
                    help="docker = scorer-like container per task (Colima); subprocess = no isolation, broken grading")
    ap.add_argument("--image", default=C.SANDBOX_IMAGE)
    ap.add_argument("--keep-containers", action="store_true", help="debug: keep task containers running after the run")
    ap.add_argument("--max-time-minutes", type=float, help="override eval_config (local hardware is slower)")
    return ap.parse_args(argv)


def main() -> int:
    try:
        return AgentRun(parse_args()).run()
    except FileExistsError as exc:
        print(exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
