"""Spec for HarnessSession, RunRecorder and sandbox_patches (no Docker needed)."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from common.repo_utils import sha256s
from local_eval import constants as C
from local_eval import sandbox_patches
from local_eval.run_recorder import RunRecorder
from local_eval.session import AgentSettings, HarnessSession
from local_eval.task_source import PUBLIC


def test_patched_symbols_still_exist_in_installed_harness() -> None:
    assert sandbox_patches.self_check() == []


def test_grading_config(tmp_path: Path) -> None:
    cfg = HarnessSession.for_grading(PUBLIC, tmp_path).build_config()
    assert cfg.sandbox == "docker" and cfg.image == C.SANDBOX_IMAGE
    assert cfg.verification_timeout_seconds == C.DEFAULT_VERIFICATION_TIMEOUT_SECONDS
    assert Path(cfg.tasks_path) == PUBLIC.tasks_file


def test_agent_config_uses_eval_section_and_override(tmp_path: Path) -> None:
    from adk_submission import ModelRegistry
    settings = AgentSettings({"max_time_minutes": 7, "max_tool_calls": 28, "max_turns": 80, "timeout_seconds": 240},
                             max_time_minutes=12)
    s = HarnessSession.for_agent(PUBLIC, tmp_path, bundle=tmp_path, models=ModelRegistry(), settings=settings)
    assert s.is_docker and s.wheels_dir is None
    cfg = s.build_config()
    assert cfg.max_time_minutes == 12 and cfg.max_tool_calls == 28 and cfg.max_turns == 80
    assert cfg.timeout_seconds == 240
    assert cfg.events_compaction_config.token_threshold == C.EVENTS_COMPACTION["token_threshold"]
    assert cfg.context_cache_config.min_tokens == C.CONTEXT_CACHE["min_tokens"]


def test_agent_settings_default_time() -> None:
    assert AgentSettings({}).time_minutes == C.DEFAULT_MAX_TIME_MINUTES
    assert AgentSettings({"max_time_minutes": 7}).time_minutes == 7


def test_recorder_writes_summary_info_and_task_files(tmp_path: Path) -> None:
    rec = RunRecorder.create(tmp_path / "run", fields=["instance_id", "resolved"])
    rec.write_info({"run_name": "x"})
    rec.add_row({"instance_id": "a_1", "resolved": True, "ignored": 1})
    rec.add_row({"instance_id": "b_2", "resolved": False})
    rec.save_task("a_1", {"k": 1}, patch="diff --git a b\n\n")
    rows = list(csv.DictReader(open(rec.summary_path)))
    assert [r["instance_id"] for r in rows] == ["a_1", "b_2"]
    assert json.loads((rec.run_dir / "run_info.json").read_text())["run_name"] == "x"
    assert (rec.run_dir / "patches" / "a_1.patch").read_text() == "diff --git a b\n"
    assert json.loads((rec.run_dir / "task_results" / "a_1.json").read_text()) == {"k": 1}


def test_recorder_refuses_existing_run(tmp_path: Path) -> None:
    (tmp_path / "run").mkdir()
    (tmp_path / "run" / "x").write_text("")
    with pytest.raises(FileExistsError):
        RunRecorder.create(tmp_path / "run", fields=["a"])


def test_sha256s(tmp_path: Path) -> None:
    (tmp_path / "a.txt").write_text("x")
    assert list(sha256s(tmp_path)) == ["a.txt"] and len(sha256s(tmp_path)["a.txt"]) == 12


def test_settings_typed_budgets() -> None:
    s = AgentSettings({"timeout_seconds": 240, "max_tool_calls": 28})
    assert (s.timeout_seconds, s.max_tool_calls, s.max_turns) == (240, 28, None)
    assert s.verification_timeout_seconds == C.DEFAULT_VERIFICATION_TIMEOUT_SECONDS


def test_recorder_save_grade(tmp_path: Path) -> None:
    from types import SimpleNamespace
    rec = RunRecorder.create(tmp_path / "r", fields=["a"])
    rec.save_grade("t.gold", SimpleNamespace(resolved=True, test_exit_code=0, error_message=None, test_output="ok"))
    assert (rec.run_dir / "test_outputs" / "t.gold.txt").read_text() == "resolved=True exit=0 error=None\n\nok"
