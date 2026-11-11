"""Validate the submission folder and build submission.zip.

Checks mirror the documented harness rules (data/HARNESS_README.md §2) plus gotchas found during EDA:
- exactly one root config (agent.yaml / agent.yml / root_agent.yaml / root_agent.yml)
- allowed file extensions only, no symlinks, no hidden files, total size < 3 GiB
- every YAML parses; `!include` paths are relative, resolve inside the submission, depth <= 10, no cycles
  (the official sample uses `../prompts/...` from sub_agents/, so `..` is fine while it stays inside)
- one base model across all agents, from the allowed list; adapters referenced actually exist
- tool names are known harness tools; agent_tool / sub_agent config paths exist
- generation limits (max_output_tokens, thinking_budget) and no forbidden config fields
- instructions contain no `{name}` placeholders except known session-state keys
- eval_config.yaml uses known keys

Usage:
    python src/utils/package.py                 # validate + build ./submission.zip
    python src/utils/package.py --check-only    # validate only
    python src/utils/package.py --src submission --out submission.zip
"""

from __future__ import annotations

import argparse
import re
import sys
import zipfile
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]

ROOT_CONFIG_NAMES = ("agent.yaml", "agent.yml", "root_agent.yaml", "root_agent.yml")
ALLOWED_EXTENSIONS = {".yaml", ".yml", ".md", ".txt", ".py", ".json", ".safetensors"}
MAX_TOTAL_BYTES = 3 * 1024**3
MAX_INCLUDE_DEPTH = 10
ALLOWED_MODELS = {
    "gemma-4-31b-it-qat-w4a16-ct",
    "gemma-4-12b-it-qat-w4a16-ct",
    "gemma-4-e4b-it-qat-w4a16-ct",
    "gemma-4-e2b-it-qat-w4a16-ct",
}
KNOWN_TOOLS = {
    "run_command", "submit_patch", "get_status", "read_file", "edit_file", "write_file",
    "get_code_neighbors", "search_similar_code", "get_code_subgraph",
}
AGENT_CLASSES = {"LlmAgent", "SequentialAgent", "ParallelAgent", "LoopAgent"}
# Session-state keys the harness sets. `hints` only exists when hints_text is non-empty (never in the public set).
STATE_KEYS_ALWAYS = {"problem_description"}
STATE_KEYS_SOMETIMES = {"hints"}
FORBIDDEN_GEN_FIELDS = {"tools", "system_instruction", "http_options", "safety_settings", "response_schema"}
EVAL_KEYS = {"timeout_seconds", "max_tool_calls", "max_time_minutes", "max_turns", "verification_timeout_seconds"}
TOKEN_LIMIT = 32_768


class Report:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def error(self, msg: str) -> None:
        self.errors.append(msg)

    def warn(self, msg: str) -> None:
        self.warnings.append(msg)


# ---------------------------------------------------------------- YAML with sandboxed !include

class _IncludeLoader(yaml.SafeLoader):
    pass


def load_yaml(path: Path, root: Path, report: Report, stack: tuple[Path, ...] = ()) -> object:
    """Load a YAML file, resolving `!include` relative to the including file, with the harness's restrictions."""
    if len(stack) > MAX_INCLUDE_DEPTH:
        report.error(f"{path.relative_to(root)}: !include depth exceeds {MAX_INCLUDE_DEPTH}")
        return None
    if path in stack:
        report.error(f"{path.relative_to(root)}: !include cycle")
        return None

    def include(loader: yaml.Loader, node: yaml.Node) -> object:
        rel = loader.construct_scalar(node)
        if not rel or "\x00" in rel or Path(rel).is_absolute():
            report.error(f"{path.relative_to(root)}: forbidden !include path {rel!r}")
            return None
        target = (path.parent / rel)
        if target.is_symlink() or not target.resolve().is_relative_to(root.resolve()):
            report.error(f"{path.relative_to(root)}: !include escapes the submission: {rel!r}")
            return None
        if not target.is_file():
            report.error(f"{path.relative_to(root)}: !include target missing: {rel!r}")
            return None
        if target.suffix in (".md", ".txt"):
            return target.read_text(encoding="utf-8")
        if target.suffix in (".yaml", ".yml"):
            return load_yaml(target, root, report, stack + (path,))
        report.error(f"{path.relative_to(root)}: !include must target .md/.txt/.yaml/.yml: {rel!r}")
        return None

    loader_cls = type("L", (_IncludeLoader,), {})
    loader_cls.add_constructor("!include", include)
    try:
        return yaml.load(path.read_text(encoding="utf-8"), Loader=loader_cls)
    except yaml.YAMLError as exc:
        report.error(f"{path.relative_to(root)}: YAML parse error: {exc}")
        return None


# ---------------------------------------------------------------- checks

def check_files(root: Path, report: Report) -> list[Path]:
    files: list[Path] = []
    total = 0
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root)
        if p.is_symlink():
            report.error(f"symlink not allowed: {rel}")
            continue
        if any(part.startswith(".") for part in rel.parts):
            report.warn(f"hidden file skipped (not packaged): {rel}")
            continue
        if p.is_dir():
            continue
        if p.suffix not in ALLOWED_EXTENSIONS:
            report.error(f"disallowed file type: {rel}")
            continue
        total += p.stat().st_size
        files.append(p)
    if total >= MAX_TOTAL_BYTES:
        report.error(f"total size {total / 1024**3:.2f} GiB exceeds 3 GiB")
    return files


def check_instruction(text: str, where: str, report: Report) -> None:
    for name in re.findall(r"\{+([^{}]*)\}+", text):
        key = name.strip().removesuffix("?")
        optional = name.strip().endswith("?")
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key):
            continue  # ADK leaves non-identifier braces alone
        if key in STATE_KEYS_ALWAYS or optional:
            continue
        if key in STATE_KEYS_SOMETIMES:
            report.error(f"{where}: {{{key}}} is only set for some tasks; use {{{key}?}} or remove it")
        else:
            report.error(f"{where}: unknown state placeholder {{{key}}} (ADK will fail); remove the braces")
    tokens = len(text) // 4
    if tokens > 8000:
        report.warn(f"{where}: instruction is ~{tokens} tokens; it is resent every turn")


def check_generation(cfg: object, where: str, report: Report) -> None:
    if cfg is None:
        return
    if not isinstance(cfg, dict):
        report.error(f"{where}: generate_content_config must be a mapping")
        return
    for f in FORBIDDEN_GEN_FIELDS & cfg.keys():
        report.error(f"{where}: forbidden generate_content_config field {f!r}")
    mot = cfg.get("max_output_tokens")
    if mot is not None and not (1 <= int(mot) <= TOKEN_LIMIT):
        report.error(f"{where}: max_output_tokens {mot} outside 1..{TOKEN_LIMIT}")
    if mot is not None and int(mot) > 16_384:
        report.warn(f"{where}: max_output_tokens {mot} leaves little room for the prompt in a 32k window")
    tc = cfg.get("thinking_config") or {}
    tb = tc.get("thinking_budget")
    if tb is not None and not (0 <= int(tb) <= TOKEN_LIMIT):
        report.error(f"{where}: thinking_budget {tb} outside 0..{TOKEN_LIMIT}")
    if tb is not None and mot is not None and int(tb) >= int(mot):
        report.warn(f"{where}: thinking_budget >= max_output_tokens; a long thought can cut off the tool call")
    if "thinking_level" in tc:
        report.warn(f"{where}: thinking_level is dropped on vLLM's /v1 endpoint; prefer thinking_budget")


def check_agent(cfg: object, path: Path, root: Path, report: Report, models: set[str], seen: set[Path],
                is_root: bool = False) -> None:
    where = str(path.relative_to(root))
    if path in seen:
        return
    seen.add(path)
    if not isinstance(cfg, dict):
        report.error(f"{where}: agent config must be a mapping")
        return
    cls = cfg.get("agent_class", "LlmAgent")
    if cls not in AGENT_CLASSES:
        report.error(f"{where}: unknown agent_class {cls!r}")
    if not cfg.get("name"):
        report.error(f"{where}: missing 'name'")

    if cls == "LlmAgent":
        model = cfg.get("model")
        if not model:
            report.error(f"{where}: missing 'model'")
        else:
            models.add(model)
            if model not in ALLOWED_MODELS:
                report.error(f"{where}: model {model!r} not in the allowed list")
        adapter = cfg.get("adapter")
        if adapter:
            adir = root / "adapters" / adapter
            if not (adir / "adapter_config.json").is_file() or not (adir / "adapter_model.safetensors").is_file():
                report.error(f"{where}: adapter {adapter!r} missing adapter_config.json / adapter_model.safetensors")
        instr = cfg.get("instruction")
        if isinstance(instr, str):
            check_instruction(instr, where, report)
        elif instr is None:
            report.warn(f"{where}: no instruction")
        check_generation(cfg.get("generate_content_config"), where, report)

        tools = cfg.get("tools") or []
        names = []
        for t in tools:
            if isinstance(t, str):
                names.append(t)
                if t not in KNOWN_TOOLS:
                    report.error(f"{where}: unknown tool {t!r}")
            elif isinstance(t, dict) and "agent_tool" in t:
                sub = (t["agent_tool"] or {}).get("config_path")
                check_sub_config(sub, path, root, report, models, seen)
            elif isinstance(t, dict):
                check_agent(t, path, root, report, models, seen)  # inline agent
        if is_root and "submit_patch" not in names:
            report.warn(f"{where}: no submit_patch tool (harness will still capture the working-tree diff)")
        if "search_similar_code" in names:
            report.warn(f"{where}: search_similar_code can return >100k chars and overflow the context")
        if cfg.get("skills"):
            for s in cfg["skills"]:
                if not (root / s / "SKILL.md").is_file():
                    report.error(f"{where}: skill {s!r} has no SKILL.md")

    for sub in cfg.get("sub_agents") or []:
        if isinstance(sub, dict) and "config_path" in sub:
            check_sub_config(sub["config_path"], path, root, report, models, seen)
        elif isinstance(sub, dict):
            check_agent(sub, path, root, report, models, seen)

    if cls == "LoopAgent":
        mi = cfg.get("max_iterations", 500)
        if not (1 <= int(mi) <= 500):
            report.error(f"{where}: max_iterations {mi} outside 1..500")


def check_sub_config(rel: str | None, parent: Path, root: Path, report: Report, models: set[str], seen: set[Path]) -> None:
    where = str(parent.relative_to(root))
    if not rel:
        report.error(f"{where}: agent reference without config_path")
        return
    if Path(rel).is_absolute() or not (parent.parent / rel).resolve().is_relative_to(root.resolve()):
        report.error(f"{where}: config_path escapes the submission: {rel!r}")
        return
    target = (parent.parent / rel).resolve()
    if not target.is_file():
        # some configs give paths relative to the submission root
        target = (root / rel).resolve()
    if not target.is_file():
        report.error(f"{where}: config_path not found: {rel!r}")
        return
    check_agent(load_yaml(target, root, report), target, root, report, models, seen)


def check_eval_config(root: Path, report: Report) -> dict:
    cfgs = [root / n for n in ("eval_config.yaml", "eval_config.yml") if (root / n).is_file()]
    if not cfgs:
        report.warn("no eval_config.yaml: harness defaults apply (60 min/task would overrun 12 h)")
        return {}
    data = load_yaml(cfgs[0], root, report) or {}
    section = data.get("evaluation", data) if isinstance(data, dict) else {}
    for k in set(section) - EVAL_KEYS:
        report.warn(f"eval_config: unknown key {k!r}")
    t = section.get("timeout_seconds")
    if t is not None and int(t) < 240:
        report.warn(f"eval_config: timeout_seconds={t} also bounds the scoring pytest run; < 240 s can fail correct patches")
    m = section.get("max_time_minutes")
    if m is not None and float(m) * 120 > 12 * 60:
        report.warn(f"eval_config: max_time_minutes={m} x ~120 tasks = {float(m) * 2:.0f} h if every task used its cap (limit 12 h)")
    return section


# ---------------------------------------------------------------- main

def validate(root: Path) -> tuple[Report, list[Path], dict]:
    report = Report()
    roots = [root / n for n in ROOT_CONFIG_NAMES if (root / n).is_file()]
    if len(roots) != 1:
        report.error(f"expected exactly one root config, found {[p.name for p in roots]}")
        return report, [], {}
    files = check_files(root, report)
    models: set[str] = set()
    check_agent(load_yaml(roots[0], root, report), roots[0], root, report, models, set(), is_root=True)
    if len(models) > 1:
        report.error(f"all agents must share one base model, found {sorted(models)}")
    evals = check_eval_config(root, report)
    return report, files, {"models": models, "eval": evals, "root_config": roots[0].name}


def build_zip(root: Path, files: list[Path], out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for f in files:  # files only, no directory entries, paths relative to the submission root
            z.write(f, f.relative_to(root).as_posix())


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--src", default=str(REPO_ROOT / "submission"), help="submission folder")
    ap.add_argument("--out", default=str(REPO_ROOT / "submission.zip"), help="zip to write")
    ap.add_argument("--check-only", action="store_true", help="validate without building the zip")
    args = ap.parse_args()

    root = Path(args.src).resolve()
    if not root.is_dir():
        print(f"error: {root} is not a directory")
        return 2

    report, files, info = validate(root)
    print(f"Submission: {root}")
    if info:
        print(f"  root config : {info['root_config']}")
        print(f"  model       : {', '.join(sorted(info['models'])) or '-'}")
        print(f"  eval config : {info['eval'] or 'defaults'}")
        print(f"  files       : {len(files)} ({sum(f.stat().st_size for f in files) / 1024:.1f} KiB)")
    for w in report.warnings:
        print(f"  WARN  {w}")
    for e in report.errors:
        print(f"  ERROR {e}")
    if report.errors:
        print(f"FAILED: {len(report.errors)} error(s); zip not built.")
        return 1
    if args.check_only:
        print("OK (check only).")
        return 0

    out = Path(args.out).resolve()
    build_zip(root, files, out)
    with zipfile.ZipFile(out) as z:
        names = z.namelist()
    assert info["root_config"] in names, "root config missing from zip root"
    print(f"OK: wrote {out} ({out.stat().st_size / 1024:.1f} KiB, {len(names)} files)")
    for n in names:
        print(f"    {n}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
