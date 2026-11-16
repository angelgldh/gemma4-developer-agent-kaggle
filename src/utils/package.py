"""Validate an agent bundle (submission/ or an experiment variant) and build submission.zip.

Checks mirror the documented harness rules (data/HARNESS_README.md §2) plus gotchas found during EDA:
- exactly one root config (agent.yaml / agent.yml / root_agent.yaml / root_agent.yml)
- allowed file extensions only, no symlinks, no hidden files, total size < 3 GiB
- every YAML parses; `!include` paths are relative, resolve inside the bundle, depth <= 10, no cycles
  (the official sample uses `../prompts/...` from sub_agents/, so `..` is fine while it stays inside)
- one base model across all agents, from the allowed list; adapters referenced actually exist
- tool names are known harness tools; agent_tool / sub_agent config paths exist
- generation limits (max_output_tokens, thinking_budget) and no forbidden config fields
- instructions contain no `{name}` placeholders except known session-state keys
- eval_config.yaml uses known keys

Usage (.venv):
    python src/utils/package.py                                  # validate submission/ + build ./submission.zip
    python src/utils/package.py --check-only                     # validate only
    python src/utils/package.py --check-only --src experiments/variants/v3a
    python src/utils/package.py --src submission --out submission.zip
"""

from __future__ import annotations

import argparse
import re
import sys
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from common.constants import ALLOWED_MODELS, REPO_ROOT, SUBMISSION_DIR, TOKEN_LIMIT
from common.repo_utils import eval_section, find_eval_config
from utils import constants as C


class Report:
    """Errors (block the zip) and warnings (printed) collected during validation."""

    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def error(self, msg: str) -> None:
        self.errors.append(msg)

    def warn(self, msg: str) -> None:
        self.warnings.append(msg)


@dataclass
class ValidationResult:
    report: Report
    files: list[Path] = field(default_factory=list)
    info: dict = field(default_factory=dict)


class _IncludeLoader(yaml.SafeLoader):
    pass


class BundleValidator:
    """Validates one bundle folder. `validate()` returns the report, the files to package and summary info."""

    def __init__(self, root: Path) -> None:
        self.root = Path(root).resolve()
        self.report = Report()
        self.models: set[str] = set()
        self._seen: set[Path] = set()
        self._declared_skills: set[Path] = set()

    # ---- public ---------------------------------------------------------------------------------------------------
    def validate(self) -> ValidationResult:
        roots = [self.root / n for n in C.ROOT_CONFIG_NAMES if (self.root / n).is_file()]
        if len(roots) != 1:
            self.report.error(f"expected exactly one root config, found {[p.name for p in roots]}")
            return ValidationResult(self.report)
        files = self._check_files()
        self._check_agent(self.load_yaml(roots[0]), roots[0], is_root=True)
        if len(self.models) > 1:
            self.report.error(f"all agents must share one base model, found {sorted(self.models)}")
        self._check_undeclared_skills()
        evals = self._check_eval_config()
        return ValidationResult(self.report, files,
                                {"models": self.models, "eval": evals, "root_config": roots[0].name})

    # ---- YAML with sandboxed !include ---------------------------------------------------------------------------
    def load_yaml(self, path: Path, stack: tuple[Path, ...] = ()) -> object:
        """Load a YAML file, resolving `!include` relative to the including file, with the harness's restrictions."""
        rel_path = path.relative_to(self.root)
        if len(stack) > C.MAX_INCLUDE_DEPTH:
            self.report.error(f"{rel_path}: !include depth exceeds {C.MAX_INCLUDE_DEPTH}")
            return None
        if path in stack:
            self.report.error(f"{rel_path}: !include cycle")
            return None

        def include(loader: yaml.Loader, node: yaml.Node) -> object:
            rel = loader.construct_scalar(node)
            if not rel or "\x00" in rel or Path(rel).is_absolute():
                self.report.error(f"{rel_path}: forbidden !include path {rel!r}")
                return None
            target = path.parent / rel
            if target.is_symlink() or not target.resolve().is_relative_to(self.root):
                self.report.error(f"{rel_path}: !include escapes the submission: {rel!r}")
                return None
            if not target.is_file():
                self.report.error(f"{rel_path}: !include target missing: {rel!r}")
                return None
            if target.suffix in C.INCLUDE_TEXT_SUFFIXES:
                return target.read_text(encoding="utf-8")
            if target.suffix in C.INCLUDE_YAML_SUFFIXES:
                return self.load_yaml(target.resolve(), stack + (path,))
            self.report.error(f"{rel_path}: !include must target .md/.txt/.yaml/.yml: {rel!r}")
            return None

        loader_cls = type("L", (_IncludeLoader,), {})
        loader_cls.add_constructor("!include", include)
        try:
            return yaml.load(path.read_text(encoding="utf-8"), Loader=loader_cls)  # noqa: S506 (SafeLoader subclass)
        except yaml.YAMLError as exc:
            self.report.error(f"{rel_path}: YAML parse error: {exc}")
            return None

    # ---- checks ---------------------------------------------------------------------------------------------------
    def _check_files(self) -> list[Path]:
        files: list[Path] = []
        total = 0
        for p in sorted(self.root.rglob("*")):
            rel = p.relative_to(self.root)
            if p.is_symlink():
                self.report.error(f"symlink not allowed: {rel}")
                continue
            if any(part.startswith(".") for part in rel.parts):
                self.report.warn(f"hidden file skipped (not packaged): {rel}")
                continue
            if p.is_dir():
                continue
            if p.suffix not in C.ALLOWED_EXTENSIONS:
                self.report.error(f"disallowed file type: {rel}")
                continue
            total += p.stat().st_size
            files.append(p)
        if total >= C.MAX_TOTAL_BYTES:
            self.report.error(f"total size {total / 1024**3:.2f} GiB exceeds 3 GiB")
        return files

    def _check_instruction(self, text: str, where: str) -> None:
        for name in re.findall(r"\{+([^{}]*)\}+", text):
            key = name.strip().removesuffix("?")
            optional = name.strip().endswith("?")
            if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key):
                continue  # ADK leaves non-identifier braces alone
            if key in C.STATE_KEYS_ALWAYS or optional:
                continue
            if key in C.STATE_KEYS_SOMETIMES:
                self.report.error(f"{where}: {{{key}}} is only set for some tasks; use {{{key}?}} or remove it")
            else:
                self.report.error(f"{where}: unknown state placeholder {{{key}}} (ADK will fail); remove the braces")
        tokens = len(text) // C.CHARS_PER_TOKEN
        if tokens > C.INSTRUCTION_WARN_TOKENS:
            self.report.warn(f"{where}: instruction is ~{tokens} tokens; it is resent every turn")

    def _check_generation(self, cfg: object, where: str) -> None:
        if cfg is None:
            return
        if not isinstance(cfg, dict):
            self.report.error(f"{where}: generate_content_config must be a mapping")
            return
        for f in sorted(C.FORBIDDEN_GEN_FIELDS & cfg.keys()):
            self.report.error(f"{where}: forbidden generate_content_config field {f!r}")
        mot = cfg.get("max_output_tokens")
        if mot is not None and not (1 <= int(mot) <= TOKEN_LIMIT):
            self.report.error(f"{where}: max_output_tokens {mot} outside 1..{TOKEN_LIMIT}")
        if mot is not None and int(mot) > C.MAX_OUTPUT_WARN_TOKENS:
            self.report.warn(f"{where}: max_output_tokens {mot} leaves little room for the prompt in a 32k window")
        tc = cfg.get("thinking_config") or {}
        tb = tc.get("thinking_budget")
        if tb is not None and not (0 <= int(tb) <= TOKEN_LIMIT):
            self.report.error(f"{where}: thinking_budget {tb} outside 0..{TOKEN_LIMIT}")
        if tb is not None and mot is not None and int(tb) >= int(mot):
            self.report.warn(f"{where}: thinking_budget >= max_output_tokens; a long thought can cut off the tool call")
        if "thinking_level" in tc:
            self.report.warn(f"{where}: thinking_level is dropped on vLLM's /v1 endpoint; prefer thinking_budget")

    def _check_agent(self, cfg: object, path: Path, is_root: bool = False) -> None:
        where = str(path.relative_to(self.root))
        if path in self._seen:
            return
        self._seen.add(path)
        if not isinstance(cfg, dict):
            self.report.error(f"{where}: agent config must be a mapping")
            return
        cls = cfg.get("agent_class", C.DEFAULT_AGENT_CLASS)
        if cls not in C.AGENT_CLASSES:
            self.report.error(f"{where}: unknown agent_class {cls!r}")
        if not cfg.get("name"):
            self.report.error(f"{where}: missing 'name'")
        if cls == C.DEFAULT_AGENT_CLASS:
            self._check_llm_agent(cfg, path, where, is_root)
        for sub in cfg.get("sub_agents") or []:
            if isinstance(sub, dict) and "config_path" in sub:
                self._check_sub_config(sub["config_path"], path)
            elif isinstance(sub, dict):
                self._check_agent(sub, path)
        if cls == "LoopAgent":
            mi = cfg.get("max_iterations", C.LOOP_MAX_ITERATIONS)
            if not (1 <= int(mi) <= C.LOOP_MAX_ITERATIONS):
                self.report.error(f"{where}: max_iterations {mi} outside 1..{C.LOOP_MAX_ITERATIONS}")

    def _check_llm_agent(self, cfg: dict, path: Path, where: str, is_root: bool) -> None:
        model = cfg.get("model")
        if not model:
            self.report.error(f"{where}: missing 'model'")
        else:
            self.models.add(model)
            if model not in ALLOWED_MODELS:
                self.report.error(f"{where}: model {model!r} not in the allowed list")
        adapter = cfg.get("adapter")
        if adapter:
            adir = self.root / "adapters" / adapter
            if not all((adir / f).is_file() for f in C.ADAPTER_FILES):
                self.report.error(f"{where}: adapter {adapter!r} missing {' / '.join(C.ADAPTER_FILES)}")
        instr = cfg.get("instruction")
        if isinstance(instr, str):
            self._check_instruction(instr, where)
        elif instr is None:
            self.report.warn(f"{where}: no instruction")
        self._check_generation(cfg.get("generate_content_config"), where)

        names = []
        for t in cfg.get("tools") or []:
            if isinstance(t, str):
                names.append(t)
                if t not in C.KNOWN_TOOLS:
                    self.report.error(f"{where}: unknown tool {t!r}")
            elif isinstance(t, dict) and "agent_tool" in t:
                self._check_sub_config((t["agent_tool"] or {}).get("config_path"), path)
            elif isinstance(t, dict):
                self._check_agent(t, path)  # inline agent
        if is_root and "submit_patch" not in names:
            self.report.warn(f"{where}: no submit_patch tool (harness will still capture the working-tree diff)")
        for s in cfg.get("skills") or []:
            self._check_skill(s, where)

    # ---- skills ---------------------------------------------------------------------------------------------------
    def _check_skill(self, rel: str, where: str) -> None:
        """ADK rules: SKILL.md frontmatter with name (= folder, kebab-case, <= 64) and description (1-1024)."""
        folder = (self.root / rel).resolve()
        if not folder.is_relative_to(self.root):
            self.report.error(f"{where}: skill path escapes the submission: {rel!r}")
            return
        md = folder / C.SKILL_FILE
        if not md.is_file():
            self.report.error(f"{where}: skill {rel!r} has no {C.SKILL_FILE}")
            return
        self._declared_skills.add(folder)
        m = re.match(r"^---\s*\n(.*?)\n---\s*(\n|$)", md.read_text(encoding="utf-8"), re.S)
        try:
            front = yaml.safe_load(m.group(1)) if m else None
        except yaml.YAMLError:
            front = None
        if not isinstance(front, dict):
            self.report.error(f"{rel}/{C.SKILL_FILE}: needs YAML frontmatter between --- lines")
            return
        name, desc = str(front.get("name") or ""), str(front.get("description") or "")
        if name != folder.name:
            self.report.error(f"{rel}: skill name {name!r} does not match its folder {folder.name!r}")
        if not re.match(C.SKILL_NAME_PATTERN, name):
            self.report.error(f"{rel}: skill name {name!r} must be lowercase kebab-case (a-z, 0-9, hyphens)")
        if len(name) > C.SKILL_NAME_MAX:
            self.report.error(f"{rel}: skill name is {len(name)} chars (max {C.SKILL_NAME_MAX})")
        if not 1 <= len(desc) <= C.SKILL_DESCRIPTION_MAX:
            self.report.error(f"{rel}: skill description must be 1-{C.SKILL_DESCRIPTION_MAX} chars (has {len(desc)})")
        scripts = folder / C.SKILL_SCRIPTS_DIR
        for f in sorted(scripts.rglob("*")) if scripts.is_dir() else []:
            if f.is_file() and f.suffix not in C.SKILL_SCRIPT_SUFFIXES:
                self.report.error(f"{rel}: scripts/ may only hold .py files: {f.name}")

    def _check_undeclared_skills(self) -> None:
        skills_root = self.root / C.SKILLS_DIR
        for md in sorted(skills_root.glob(f"*/{C.SKILL_FILE}")) if skills_root.is_dir() else []:
            if md.parent.resolve() not in self._declared_skills:
                self.report.warn(f"skill folder {md.parent.relative_to(self.root)} is not declared by any agent")

    def _check_sub_config(self, rel: str | None, parent: Path) -> None:
        where = str(parent.relative_to(self.root))
        if not rel:
            self.report.error(f"{where}: agent reference without config_path")
            return
        if Path(rel).is_absolute() or not (parent.parent / rel).resolve().is_relative_to(self.root):
            self.report.error(f"{where}: config_path escapes the submission: {rel!r}")
            return
        target = (parent.parent / rel).resolve()
        if not target.is_file():
            target = (self.root / rel).resolve()  # some configs give paths relative to the bundle root
        if not target.is_file():
            self.report.error(f"{where}: config_path not found: {rel!r}")
            return
        self._check_agent(self.load_yaml(target), target)

    def _check_eval_config(self) -> dict:
        path = find_eval_config(self.root)
        if path is None:
            self.report.warn("no eval_config.yaml: harness defaults apply (60 min/task would overrun 12 h)")
            return {}
        section = eval_section(self.load_yaml(path))
        for k in sorted(set(section) - C.EVAL_KEYS):
            self.report.warn(f"eval_config: unknown key {k!r}")
        t = section.get("timeout_seconds")
        if t is not None and int(t) < C.MIN_TIMEOUT_SECONDS:
            self.report.warn(f"eval_config: timeout_seconds={t} also bounds the scoring pytest run; "
                             f"< {C.MIN_TIMEOUT_SECONDS} s can fail correct patches")
        m = section.get("max_time_minutes")
        if m is not None and float(m) * C.HIDDEN_TASKS_ESTIMATE > C.TOTAL_BUDGET_HOURS * 60:
            hours = float(m) * C.HIDDEN_TASKS_ESTIMATE / 60
            self.report.warn(f"eval_config: max_time_minutes={m} x ~{C.HIDDEN_TASKS_ESTIMATE} tasks = {hours:.0f} h "
                             f"if every task used its cap (limit {C.TOTAL_BUDGET_HOURS} h)")
        return section


def build_zip(root: Path, files: list[Path], out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for f in files:  # files only, no directory entries, paths relative to the bundle root
            z.write(f, f.relative_to(root).as_posix())


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--src", default=str(SUBMISSION_DIR), help="bundle folder")
    ap.add_argument("--out", default=str(REPO_ROOT / "submission.zip"), help="zip to write")
    ap.add_argument("--check-only", action="store_true", help="validate without building the zip")
    args = ap.parse_args()

    root = Path(args.src).resolve()
    if not root.is_dir():
        print(f"error: {root} is not a directory")
        return 2

    result = BundleValidator(root).validate()
    report, files, info = result.report, result.files, result.info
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
