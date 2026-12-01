"""Spec for teacher_hints.HintBuilder: the privileged hint for teacher runs (synthetic tasks only)."""

from __future__ import annotations

from utils.teacher_hints import HintBuilder

PATCH = """diff --git a/pkg/a.py b/pkg/a.py
--- a/pkg/a.py
+++ b/pkg/a.py
@@ -1 +1 @@
-x = 1
+x = 2
diff --git a/pkg/b.py b/pkg/b.py
--- a/pkg/b.py
+++ b/pkg/b.py
@@ -1 +1 @@
-y = 1
+y = 2
"""
TEST_PATCH = """diff --git a/tests/test_a.py b/tests/test_a.py
--- a/tests/test_a.py
+++ b/tests/test_a.py
@@ -1,2 +1,8 @@
 def test_old():
     pass
+def test_new_value():
+    assert True
+class TestThing:
+    async def test_async_case(self):
+        pass
"""


def task(**kw) -> dict:
    return {"instance_id": "t1", "patch": PATCH, "test_patch": TEST_PATCH, "hints_text": "", **kw}


def test_hint_names_gold_files_and_added_tests() -> None:
    hint = HintBuilder().hint(task())
    assert "pkg/a.py, pkg/b.py" in hint
    assert "tests/test_a.py::test_new_value" in hint and "tests/test_a.py::test_async_case" in hint
    assert "test_old" not in hint                                  # context lines are not added tests


def test_added_tests_are_capped_and_listed_for_filtering() -> None:
    many = "".join(f"+def test_n{i}():\n+    pass\n" for i in range(20))
    t = task(test_patch="+++ b/tests/test_m.py\n" + many)
    b = HintBuilder()
    assert b.hint(t).count("::test_n") == 8
    assert len(b.added_tests(t)) == 20                             # the filter checks all of them


def test_hints_text_keeps_the_public_hint_first() -> None:
    assert HintBuilder().hints_text(task(hints_text="Look at a.")).startswith("Look at a.\n\n")
    assert HintBuilder().hints_text(task()).startswith("The fix changes")
