---
name: step2-locate-code-with-grep-and-graph-tools
description: Use at step 2, right after reading the task and before any edit. How to find the exact file, function and line to change with git grep, a file outline script and the code-graph tools, in few calls and without reading whole files.
---

# Step 2: locate the code to change

Goal: name the **file, function and line** to change. As soon as you can, stop searching and go to step 3.

## Search order
1. Search the exact names from the task (functions, classes, parameters, flags, error messages):
   `git grep -n "exact_name" -- ':!docs*'`
   If nothing matches, try a shorter part of the name or a key word from an error message.
2. See the structure of a candidate file in one call, instead of reading it:
   `run_skill_script(skill_name="step2-locate-code-with-grep-and-graph-tools", file_path="scripts/outline_file.py", args=["path/to/file.py"])`
   It prints every class and function with its line range.
3. Read only the window you need: `read_file` with `start_line`/`end_line`, about 30 lines before to 60 lines after
   the match. Never read a file from the top, never page through it.
4. Use the graph tools only to follow calls between sync functions:
   - `search_similar_code(query="Class.method", k=3)`: similar code elsewhere (the same bug may need fixing twice).
   - `get_code_neighbors(node="Class.method")`: who calls it and what it calls.
   They take symbol names, not free text. They do not know async functions or constants. If a graph tool returns
   an error or nothing useful, go back to `git grep`; do not retry it.
5. How was something similar done before? `git log --oneline -S "text" -- path` (cheap, often decisive).

## Do not
- Re-read a range or repeat a command: the result does not change. If you lost track, `git grep -n` the name again.
- Open docs, changelogs or tests to locate source code (tests are for step 4).
- Keep searching once you know the file and function: an imperfect first edit you can test beats more reading.

## Done when
You can say: "change `function` in `path/file.py` around line N, so that <behaviour from the task>". Call
`get_status` (free), then load `step3-make-minimal-safe-edit`.
