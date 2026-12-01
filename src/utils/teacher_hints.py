"""Privileged hints for teacher runs (LoRA self-distillation).

A teacher run is v10 unchanged, except that each task's `hints_text` also names the files the reference fix changes
and the test functions the hidden test patch adds. The harness shows hints to the agent (`## Hints:` in the first
message and `{hints?}` in the instruction). Trajectories that pass are rebuilt WITHOUT the privileged part by
build_sft_data.py, and dropped if the model's text cites it. Never used for a submitted bundle.

Library module: used by build_ladder.py (--hint-bundles) and build_sft_data.py.
"""

from __future__ import annotations

import re

from common.repo_utils import diff_files
from utils import constants as C


class HintBuilder:
    """Builds the privileged hint of one task (a dict with tasks.jsonl fields)."""

    def __init__(self, max_tests: int = C.TEACHER_HINT_MAX_TESTS) -> None:
        self.max_tests = max_tests

    @staticmethod
    def added_tests(task: dict) -> list[str]:
        """`file::test_name` for every test function the test patch adds."""
        out, current = [], None
        for line in (task.get("test_patch") or "").splitlines():
            if line.startswith("+++ b/"):
                current = line[len("+++ b/"):].strip()
            elif m := re.match(C.ADDED_TEST_PATTERN, line):
                out.append(f"{current}::{m.group(1)}" if current else m.group(1))
        return list(dict.fromkeys(out))

    def hint(self, task: dict) -> str:
        files = ", ".join(diff_files(task.get("patch") or "")) or "unknown"
        tests = ", ".join(self.added_tests(task)[: self.max_tests]) or "the existing tests of those files"
        return C.TEACHER_HINT_TEMPLATE.format(files=files, tests=tests)

    def hints_text(self, task: dict) -> str:
        """The task's own public hint (if any), then the privileged one."""
        public = (task.get("hints_text") or "").strip()
        return f"{public}\n\n{self.hint(task)}" if public else self.hint(task)
