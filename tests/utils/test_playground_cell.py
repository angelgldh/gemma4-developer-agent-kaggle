"""Spec for playground_cell.py: the printed notebook cell turns the session's copy of the base bundle into the variant.

The cell is executed here with the names the debug notebook defines (AGENT_DIRS, WORKING_DIR, limits,
validate_directory), on synthetic bundles only.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from utils.playground_cell import build_cell

AGENT = "name: swe_agent\nmodel: gemma-4-31b-it-qat-w4a16-ct\ninstruction: !include prompts/system.md\n"


def bundle(root: Path, files: dict[str, str]) -> Path:
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text)
    return root


@pytest.fixture
def pair(tmp_path: Path) -> tuple[Path, Path]:
    base = bundle(tmp_path / "repo" / "v5", {"agent.yaml": AGENT, "prompts/system.md": "old prompt\n",
                                             "skills/s/SKILL.md": "---\nname: s\ndescription: d\n---\nbody\n",
                                             "prompts/unused.md": "gone\n"})
    variant = bundle(tmp_path / "repo" / "v5b", {"agent.yaml": AGENT, "prompts/system.md": "new 'prompt' \"\"\" \\n\n",
                                                 "skills/s/SKILL.md": "---\nname: s\ndescription: d\n---\nbody\n",
                                                 "prompts/extra.md": "added\n"})
    return base, variant


def run_cell(cell: str, session_base: Path, work: Path) -> dict:
    validated = []
    g = {"AGENT_DIRS": {"v5": session_base}, "WORKING_DIR": work, "limits": {},
         "validate_directory": lambda d, limits=None: validated.append(Path(d))}
    exec(cell, g)
    g["_validated"] = validated
    return g


def tree(root: Path) -> dict[str, str]:
    return {p.relative_to(root).as_posix(): p.read_text() for p in sorted(root.rglob("*")) if p.is_file()}


def test_cell_recreates_the_variant_from_the_session_base(pair, tmp_path):
    base, variant = pair
    session_base = bundle(tmp_path / "kaggle" / "submissions" / "v5", tree(base))   # what the dataset mounted
    cell = build_cell(variant, base)
    g = run_cell(cell, session_base, tmp_path / "kaggle")
    dst = g["AGENT_DIRS"]["v5b"]
    assert dst == tmp_path / "kaggle" / "submissions" / "v5b"
    assert tree(dst) == tree(variant)                       # changed, added and deleted files all applied
    assert g["_validated"] == [dst]                         # validated like the scorer
    assert tree(session_base) == tree(base)                 # the base copy in the session is untouched


def test_cell_only_carries_the_changed_files(pair):
    base, variant = pair
    cell = build_cell(variant, base)
    assert "prompts/system.md" in cell and "prompts/extra.md" in cell and "prompts/unused.md" in cell
    assert "body" not in cell                               # unchanged files are copied from the base, not pasted


def test_cell_refuses_a_session_base_that_differs_from_the_repo(pair, tmp_path):
    base, variant = pair
    files = tree(base) | {"prompts/system.md": "edited in the notebook\n"}
    session_base = bundle(tmp_path / "kaggle" / "submissions" / "v5", files)
    with pytest.raises(AssertionError, match="prompts/system.md"):
        run_cell(build_cell(variant, base), session_base, tmp_path / "kaggle")


def test_binary_files_are_refused(pair):
    base, variant = pair
    (variant / "adapters").mkdir()
    (variant / "adapters" / "a.safetensors").write_bytes(b"\0\1")
    with pytest.raises(ValueError, match="safetensors"):
        build_cell(variant, base)


def test_identical_bundles_give_no_changes(pair):
    base, _ = pair
    with pytest.raises(ValueError, match="no difference"):
        build_cell(base, base)
