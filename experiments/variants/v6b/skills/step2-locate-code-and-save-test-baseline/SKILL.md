---
name: step2-locate-code-and-save-test-baseline
description: Analyst, second. Find the exact file, function and lines to change (and every other place the same behaviour lives) with git grep and a file outline script, then save the baseline of existing tests before anyone edits.
---

# Locate the code to change, then save the test baseline

Goal: name every **file, function and line range** that must change. As soon as you can, stop searching.

## Search order
1. Search the exact names from the task: `git grep -n "exact_name" -- ':!docs*'`. If nothing matches, try a shorter
   part of the name or a key word from an error message.
2. See a file's structure in one call instead of reading it:
   `run_skill_script(skill_name="step2-locate-code-and-save-test-baseline", file_path="scripts/outline_file.py", args=["path/to/file.py"])`
3. Read only the window you need: `read_file` with `start_line`/`end_line`, about 30 lines before to 60 after the
   match. Never read a file from the top, never page through it.
4. Other places with the same behaviour: `git grep -n` the function you will change (callers, sibling functions,
   sync/async twins). List them; the broad fixer decides whether each needs the change.
5. How was something similar done before? `git log --oneline -S "text" -- path`.

Do not re-read a range or repeat a command. Do not open docs, changelogs or tests to locate source code.

## Save the baseline (one call, before any edit)
`run_skill_script(skill_name="step2-locate-code-and-save-test-baseline", file_path="scripts/p2p_baseline.py", args=["save", "path/to/main_file.py"])`
It records which existing tests pass now; the selector checks them again after each candidate.

## Done when
You can fill the TARGETS and PLAN lines of your analysis.
