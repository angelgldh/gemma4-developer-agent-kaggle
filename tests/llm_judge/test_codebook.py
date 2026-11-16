"""Spec for the failure-mode codebook (src/llm_judge/codebook.py)."""

from __future__ import annotations

from llm_judge.codebook import (
    CODEBOOK,
    FACT_RULES,
    FIX_TYPES,
    LABELS,
    PHASES,
    codebook_version,
    fact_conflicts,
    json_schema,
    label_ids,
    system_prompt,
)

FACTS = {"resolved": False, "pytest_calls": 2, "tmp_checks": 0, "checks_after_first_edit": 1, "saw_failing_tests": True, "timeout": False,
         "hit_call_cap": False, "text_turns": 0, "submitted": True, "empty_patch": False, "extra_files": [],
         "tool_calls": 10, "call_cap": 28, "near_cap_margin": 3}


def test_labels_are_unique_and_well_formed():
    ids = label_ids()
    assert len(ids) == len(set(ids))
    for label in CODEBOOK:
        assert label.phase in PHASES and label.fixable_by in FIX_TYPES and label.definition
    assert set(FACT_RULES) <= set(LABELS)
    # every working phase from the approved table has labels
    assert {lb.phase for lb in CODEBOOK} >= {"understand", "locate", "explore", "edit", "fix", "verify", "budget",
                                             "environment", "resolved"}


def test_schema_enumerates_exactly_the_codebook():
    schema = json_schema()
    assert schema["properties"]["primary"]["enum"] == label_ids()
    assert schema["properties"]["secondary"]["items"]["enum"] == label_ids()
    assert schema["properties"]["fixable_by"]["enum"] == list(FIX_TYPES)
    assert set(schema["required"]) == set(schema["properties"])


def test_system_prompt_contains_every_label():
    prompt = system_prompt()
    assert all(f"`{i}`" in prompt for i in label_ids())


def test_version_is_a_stable_short_hash():
    assert codebook_version() == codebook_version() and len(codebook_version()) == 12


def test_fact_conflicts():
    ok = {"primary": "fix_wrong_detail", "secondary": ["verify_ignored_failure"]}
    assert fact_conflicts(ok, FACTS) == []
    never_tested = {"primary": "verify_never_tested", "secondary": []}
    assert fact_conflicts(never_tested, FACTS) and "verify_never_tested" in fact_conflicts(never_tested, FACTS)[0]
    assert fact_conflicts({"primary": "resolved_clean", "secondary": []}, FACTS)          # not resolved
    assert fact_conflicts({"primary": "fix_incomplete", "secondary": []}, {**FACTS, "resolved": True})
    assert fact_conflicts({"primary": "budget_timeout", "secondary": []}, FACTS)
    # checks that ran only before the first edit do not verify the change
    assert fact_conflicts(never_tested, {**FACTS, "checks_after_first_edit": 0}) == []
    # a failure can be seen without our PYTEST_EXIT marker: any test run makes "ignored failure" possible
    ignored = {"primary": "verify_ignored_failure", "secondary": []}
    assert fact_conflicts(ignored, {**FACTS, "saw_failing_tests": False}) == []
    assert fact_conflicts(ignored, {**FACTS, "pytest_calls": 0, "tmp_checks": 0, "checks_after_first_edit": 0})
    assert fact_conflicts({"primary": "unclear", "secondary": ["made_up"]}, FACTS) == ["made_up: not in the codebook"]
