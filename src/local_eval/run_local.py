"""Run an agent bundle locally on a Mac against a local model server (Ollama), with the official harness.

Mirrors the official getting-started notebook's EvalConfig (budgets from the bundle's eval_config.yaml,
context cache + compaction settings, submission limits), but serves the model from Ollama's OpenAI-compatible
endpoint instead of vLLM. Everything a run produces lands in one folder for later analysis:

  data/local_eval/runs/<run_name>/
    bundle/                  exact copy of the bundle that ran (model alias rewritten if --model-alias is used)
    run_info.json            git commit, bundle sha256s, model, server version, settings, task ids
    summary.csv              one row per task, rewritten after every task
    task_results/<id>.json   full TaskResult per task (patch, test output, metrics, errors)
    patches/<id>.patch
    results/                 the harness's own artifacts (traces/, logs/, ...)

Usage (harness venv, from repo root):
    data/local_eval/venv/bin/python src/local_eval/run_local.py \
        --bundle submission --model-alias gemma-4-e4b-it-qat-w4a16-ct --ollama-model gemma4:e4b-it-qat \
        --tasks rich_3905 --run-name spike_rich_3905

Sandbox: --sandbox docker (default) runs every task in the scorer's image (swebench-sandbox:latest, built by
src/local_eval/setup.sh) through Colima, with a curated per-task wheel set (src/local_eval/wheelsets.py).
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import dataclasses
import hashlib
import json
import re
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import wheelsets  # noqa: E402
DATA = REPO_ROOT / "data"
RUNS = DATA / "local_eval" / "runs"


def sha256s(folder: Path) -> dict[str, str]:
    return {str(p.relative_to(folder)): hashlib.sha256(p.read_bytes()).hexdigest()[:12]
            for p in sorted(folder.rglob("*")) if p.is_file()}


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=REPO_ROOT, capture_output=True, text=True).stdout.strip()


def to_jsonable(obj: object) -> object:
    """Dump a TaskResult (pydantic model, dataclass or plain object) without losing fields."""
    for attr in ("model_dump", "dict"):
        if hasattr(obj, attr):
            try:
                return getattr(obj, attr)()
            except Exception:
                pass
    if dataclasses.is_dataclass(obj):
        return dataclasses.asdict(obj)
    return {k: v for k, v in vars(obj).items() if not k.startswith("_")} if hasattr(obj, "__dict__") else str(obj)


def configure_docker() -> None:
    """Point the docker SDK at Colima's socket and check the daemon and the sandbox image."""
    import os
    sock = Path.home() / ".colima" / "default" / "docker.sock"
    if "DOCKER_HOST" not in os.environ and sock.exists():
        os.environ["DOCKER_HOST"] = f"unix://{sock}"
    import docker
    client = docker.from_env()
    client.ping()
    import sandbox_patches
    sandbox_patches.ensure_offline_network(client)


def load_task_ids(spec: list[str]) -> list[str]:
    ids: list[str] = []
    for s in spec:
        p = Path(s)
        ids += [l.split("#")[0].strip() for l in p.read_text().splitlines() if l.split("#")[0].strip()] if p.is_file() else [s]
    return ids


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bundle", default=str(REPO_ROOT / "submission"), help="agent bundle folder (agent.yaml at root)")
    ap.add_argument("--model-alias", help="rewrite every `model:` in the bundle to this allowed alias (e.g. the E4B alias)")
    ap.add_argument("--ollama-model", default="gemma4:e4b-it-qat", help="Ollama model tag that serves the alias")
    ap.add_argument("--api-base", default="http://localhost:11434/v1")
    ap.add_argument("--tasks", nargs="+", required=True, help="task ids and/or files with one id per line")
    ap.add_argument("--tasks-file", default=str(DATA / "tasks.jsonl"))
    ap.add_argument("--snapshots-dir", default=str(DATA / "snapshots"))
    ap.add_argument("--run-name", required=True)
    ap.add_argument("--sandbox", default="docker", choices=["docker", "subprocess"],
                    help="docker = scorer-like container per task (Colima); subprocess = no isolation, broken grading")
    ap.add_argument("--image", default="swebench-sandbox:latest")
    ap.add_argument("--keep-containers", action="store_true", help="debug: keep task containers running after the run")
    ap.add_argument("--max-time-minutes", type=float, help="override eval_config (local hardware is slower)")
    args = ap.parse_args()

    import litellm
    from google.adk.agents.context_cache_config import ContextCacheConfig
    from google.adk.apps._configs import EventsCompactionConfig
    from google.adk.models.lite_llm import LiteLlm
    from adk_submission import validate_directory
    from swegemma.config import EvalConfig, build_submission_limits
    from swegemma.evaluate import Evaluator
    from swegemma.models import load_tasks
    import yaml

    litellm.drop_params = True
    if args.sandbox == "docker":
        configure_docker()
        import sandbox_patches
        sandbox_patches.apply()
    run_dir = RUNS / args.run_name
    if run_dir.exists():
        print(f"{run_dir} exists; choose another --run-name")
        return 1
    (run_dir / "task_results").mkdir(parents=True)
    (run_dir / "patches").mkdir()

    # ---- bundle: copy, optionally retarget the model alias, validate like the scorer --------------------
    bundle = run_dir / "bundle"
    shutil.copytree(Path(args.bundle).resolve(), bundle)
    if args.model_alias:
        for y in bundle.rglob("*.y*ml"):
            y.write_text(re.sub(r"(?m)^(\s*model:\s*).*$", rf"\g<1>{args.model_alias}", y.read_text()))
    limits, gen_constraints = build_submission_limits()
    validate_directory(bundle, limits=limits)
    declared = sorted({m for y in bundle.rglob("*.y*ml") for m in re.findall(r"(?m)^\s*model:\s*(\S+)", y.read_text())})
    assert len(declared) == 1, f"expected one model alias, found {declared}"
    alias = declared[0]

    # ---- budgets from the bundle's eval_config.yaml (same as the official notebook) ------------------
    ev_path = next((bundle / n for n in ("eval_config.yaml", "eval_config.yml") if (bundle / n).is_file()), None)
    ev = (yaml.safe_load(ev_path.read_text()) or {}) if ev_path else {}
    ev = ev.get("evaluation", ev)
    max_time = args.max_time_minutes or float(ev.get("max_time_minutes", 60.0))

    # ---- model registry: the declared alias served by Ollama ----------------------------------------
    from adk_submission import ModelRegistry  # noqa: F401  (import check)
    from swegemma.cli import _build_cli_model_registry
    models_yaml = run_dir / "models.yaml"
    models_yaml.write_text(yaml.safe_dump({"models": {alias: {"path": f"openai/{args.ollama_model}", "api_base": args.api_base, "api_key": "ollama"}}}))
    models = _build_cli_model_registry(submission_dir=bundle, models_yaml_path=models_yaml)

    try:
        server_version = json.load(urllib.request.urlopen(args.api_base.replace("/v1", "") + "/api/version", timeout=5)).get("version")
    except Exception as exc:
        print(f"Model server not reachable at {args.api_base}: {exc}")
        return 1

    task_ids = load_task_ids(args.tasks)
    tasks = [t for t in load_tasks(Path(args.tasks_file)) if t.instance_id in set(task_ids)]
    missing = set(task_ids) - {t.instance_id for t in tasks}
    assert not missing, f"unknown task ids: {missing}"
    tasks.sort(key=lambda t: task_ids.index(t.instance_id))

    run_info = {
        "run_name": args.run_name, "started": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "git_commit": git("rev-parse", "--short", "HEAD"), "git_dirty": bool(git("status", "--porcelain")),
        "bundle_source": str(Path(args.bundle).resolve()), "bundle_sha256": sha256s(bundle),
        "model_alias": alias, "served_by": f"ollama {server_version}", "ollama_model": args.ollama_model,
        "sandbox": args.sandbox, "image": args.image if args.sandbox == "docker" else None, "eval_section": ev, "max_time_minutes_used": max_time,
        "task_ids": task_ids, "machine": subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True, text=True).stdout.strip(),
    }
    (run_dir / "run_info.json").write_text(json.dumps(run_info, indent=2))

    config = EvalConfig(
        tasks_path=Path(args.tasks_file), snapshots_dir=Path(args.snapshots_dir), results_dir=run_dir / "results",
        submission_dir=bundle, models=models, sandbox=args.sandbox, image=args.image,
        timeout_seconds=int(ev.get("timeout_seconds", 300)),
        verification_timeout_seconds=int(ev.get("verification_timeout_seconds", 300)),
        max_time_minutes=max_time, max_tool_calls=int(ev.get("max_tool_calls", 100)),
        max_turns=int(ev["max_turns"]) if ev.get("max_turns") is not None else None,
        limits=limits, generation_constraints=gen_constraints,
        context_cache_config=ContextCacheConfig(min_tokens=2048, ttl_seconds=1800, cache_intervals=10),
        events_compaction_config=EventsCompactionConfig(compaction_interval=15, overlap_size=2,
                                                        token_threshold=14336, event_retention_size=5),
        graph_dir=str(DATA / "graphs"), embeddings_dir=str(DATA / "embeddings"), wheels_dir=DATA / "wheels",
        verbose=True,
    )
    evaluator = Evaluator(config)
    if args.sandbox == "docker":
        sandbox_patches.use_offline_network(evaluator)
        if args.keep_containers:
            sandbox_patches.keep_containers(evaluator)

    fields = ["instance_id", "repo", "resolved", "test_exit_code", "tool_calls", "duration_seconds", "patch_chars", "error"]
    rows = []
    for i, task in enumerate(tasks, 1):
        print(f"\n[{i}/{len(tasks)}] {task.instance_id} ({task.repo})", flush=True)
        row = {"instance_id": task.instance_id, "repo": task.repo}
        t0 = time.time()
        try:
            if args.sandbox == "docker":   # scorer-like: one curated wheel set per task (see wheelsets.py)
                ws = wheelsets.build(task.instance_id, task.repo, Path(args.snapshots_dir) / f"{task.instance_id}.tgz")
                evaluator.config.wheels_dir = ws
                shutil.copy(ws / "manifest.json", run_dir / "task_results" / f"{task.instance_id}.wheels.json")
            result = asyncio.run(evaluator.evaluate_task(task=task, task_index=i, total_tasks=len(tasks)))
            dump = to_jsonable(result)
            (run_dir / "task_results" / f"{task.instance_id}.json").write_text(json.dumps(dump, indent=2, default=str))
            patch = (getattr(result, "agent_patch", "") or "").strip()
            (run_dir / "patches" / f"{task.instance_id}.patch").write_text(patch + "\n" if patch else "")
            row.update({f: getattr(result, f, None) for f in fields[2:] if f != "patch_chars"})
            row["patch_chars"] = len(patch)
        except Exception as exc:
            row.update({"resolved": False, "error": f"{type(exc).__name__}: {exc}", "duration_seconds": time.time() - t0})
        rows.append(row)
        print("  ->", {k: row.get(k) for k in ("resolved", "test_exit_code", "tool_calls", "duration_seconds", "error")}, flush=True)
        with open(run_dir / "summary.csv", "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=fields)
            w.writeheader()
            w.writerows(rows)

    if args.sandbox == "docker":
        run_info["post_install"] = sandbox_patches.POST_INSTALL_LOG
        run_info["kept_containers"] = sandbox_patches.KEPT_CONTAINERS
        (run_dir / "run_info.json").write_text(json.dumps(run_info, indent=2))
    print(f"\nResolved {sum(bool(r.get('resolved')) for r in rows)}/{len(rows)}. Run folder: {run_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
