---
name: step3-make-minimal-safe-edit
description: Use at step 3, once you know the file and function to change. How to make the smallest correct edit with edit_file or write_file without failed calls, and without breaking existing behaviour (exception types, names, imports, Python version).
---

# Step 3: make the minimal, safe edit

## Mechanics (most failed calls come from here)
- Right before `edit_file`, `read_file` the exact lines you will change (a narrow window). Copy `old_string`
  **verbatim** from that output: same indentation, same quotes, no line numbers.
- Keep `old_string` short and unique: the few lines you change plus one line of context.
- One small block per `edit_file` call. For changes in several places, make several small edits.
- If `edit_file` says the string was not found: read those lines again and copy them exactly. Never resend the same
  `old_string`.
- `write_file` needs both `filepath` and `content`, and only for a new module the task asks for.
- Edit source files only. Never edit tests, `conftest.py`, `pytest.ini`, `pyproject.toml`, `setup.cfg` or
  `tox.ini`: those edits are discarded before grading.
- Scratch files go to `/tmp` (via `run_command`), never into the repo: everything in the repo becomes your patch.
- After the edit, check the syntax: `python -m py_compile path/you/edited.py && echo SYNTAX_OK`

## Keep contracts (the hidden tests check the existing behaviour too)
- Keep exception types, public names, function signatures and return types unless the task says to change them.
  If the task asks for a better error message, change the message, not the exception type.
- Before removing an import or a helper, `git grep -n "name"` to check nothing else uses it.
- Before calling a library function you are not sure exists, check it:
  `python -c "import inspect; print(hasattr(inspect, 'unwrap'))"`.
- Match the Python version the project supports: check `requires-python` in `pyproject.toml` before using newer
  syntax. Follow the style of the surrounding code; do not reformat or retype code you are not fixing.
- Keep async functions async and await what was awaited; keep sync functions sync.
- Prefer the smallest change that makes the task true. Do not refactor, rename or "clean up" nearby code.

## Done when
The edit is in place and `py_compile` passes. Call `get_status` (free), then load
`step4-verify-change-with-targeted-tests-in-tmp`.
