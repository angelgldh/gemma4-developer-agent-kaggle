"""Spec for the bundle validator (src/utils/package.py). Synthetic bundles only."""

from __future__ import annotations

from pathlib import Path

import pytest

from utils.package import BundleValidator, build_zip

AGENT = """name: a
model: gemma-4-31b-it-qat-w4a16-ct
instruction: !include prompts/system.md
tools: [run_command, submit_patch]
"""


def make_bundle(root: Path, agent: str = AGENT, prompt: str = "Fix it.\n{problem_description}\n",
                extra: dict[str, str] | None = None) -> Path:
    (root / "prompts").mkdir(parents=True, exist_ok=True)
    (root / "agent.yaml").write_text(agent)
    (root / "prompts" / "system.md").write_text(prompt)
    (root / "eval_config.yaml").write_text("evaluation: {max_time_minutes: 5, max_tool_calls: 28, timeout_seconds: 240}\n")
    for rel, text in (extra or {}).items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text)
    return root


def errors(root: Path) -> list[str]:
    return BundleValidator(root).validate().report.errors


def test_valid_bundle_passes(tmp_path: Path) -> None:
    result = BundleValidator(make_bundle(tmp_path)).validate()
    assert result.report.errors == []
    assert result.info["models"] == {"gemma-4-31b-it-qat-w4a16-ct"}
    assert {f.name for f in result.files} == {"agent.yaml", "system.md", "eval_config.yaml"}


def test_result_info(tmp_path: Path) -> None:
    r = BundleValidator(make_bundle(tmp_path)).validate()
    report, files, info = r.report, r.files, r.info
    assert report.errors == [] and files and info["root_config"] == "agent.yaml"


def test_disallowed_extension(tmp_path: Path) -> None:
    make_bundle(tmp_path, extra={"run.sh": "echo"})
    assert any("disallowed file type" in e for e in errors(tmp_path))


def test_include_escaping_bundle_is_rejected(tmp_path: Path) -> None:
    bundle = tmp_path / "b"
    make_bundle(bundle, agent=AGENT.replace("prompts/system.md", "../outside.md"))
    (tmp_path / "outside.md").write_text("x")
    assert any("escapes the submission" in e for e in errors(bundle))


def test_include_with_dotdot_inside_bundle_is_fine(tmp_path: Path) -> None:
    sub = "name: s\nmodel: gemma-4-31b-it-qat-w4a16-ct\ninstruction: !include ../prompts/system.md\n"
    agent = AGENT + "  - agent_tool: {config_path: sub_agents/s.yaml}\n"
    make_bundle(tmp_path, agent=agent.replace("tools: [run_command, submit_patch]\n",
                                              "tools:\n  - run_command\n  - submit_patch\n"),
                extra={"sub_agents/s.yaml": sub})
    assert errors(tmp_path) == []


@pytest.mark.parametrize(("prompt", "fragment"), [
    ("{task}", "unknown state placeholder"),
    ("{hints}", "only set for some tasks"),
])
def test_bad_placeholders(tmp_path: Path, prompt: str, fragment: str) -> None:
    make_bundle(tmp_path, prompt=prompt)
    assert any(fragment in e for e in errors(tmp_path))


def test_optional_and_non_identifier_braces_are_fine(tmp_path: Path) -> None:
    make_bundle(tmp_path, prompt="{hints?} {problem_description} json {'a': 1}")
    assert errors(tmp_path) == []


def test_disallowed_model_and_mixed_models(tmp_path: Path) -> None:
    make_bundle(tmp_path, agent=AGENT.replace("gemma-4-31b-it-qat-w4a16-ct", "gpt-4"))
    assert any("not in the allowed list" in e for e in errors(tmp_path))


def test_generation_limits(tmp_path: Path) -> None:
    agent = AGENT + "generate_content_config: {max_output_tokens: 40000, tools: []}\n"
    errs = errors(make_bundle(tmp_path, agent=agent))
    assert any("max_output_tokens 40000" in e for e in errs)
    assert any("forbidden generate_content_config field 'tools'" in e for e in errs)


def test_unknown_tool(tmp_path: Path) -> None:
    make_bundle(tmp_path, agent=AGENT.replace("run_command", "browse_web"))
    assert any("unknown tool 'browse_web'" in e for e in errors(tmp_path))


def test_build_zip_has_files_at_root(tmp_path: Path) -> None:
    import zipfile
    bundle = make_bundle(tmp_path / "b")
    result = BundleValidator(bundle).validate()
    out = tmp_path / "s.zip"
    build_zip(bundle, result.files, out)
    assert set(zipfile.ZipFile(out).namelist()) == {"agent.yaml", "eval_config.yaml", "prompts/system.md"}
