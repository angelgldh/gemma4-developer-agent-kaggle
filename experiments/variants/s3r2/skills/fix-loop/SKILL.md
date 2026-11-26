---
name: fix-loop
description: Three helper commands for a bug fix (locate, show the bug with cases, verify). You do not need to load this skill; call its script directly with run_skill_script as the system prompt shows.
---

# fix-loop

One script, `scripts/fixloop.py`, with three subcommands. Arguments are a short list of strings: never put code in them.

| Call | What it does |
|---|---|
| `run_skill_script(skill_name="fix-loop", file_path="scripts/fixloop.py", args=["start", "<name from the issue>"])` | greps the name, names the closest test file, shows the file's git history, opens /tmp/notes.md |
| `run_skill_script(skill_name="fix-loop", file_path="scripts/fixloop.py", args=["repro"])` | runs /tmp/cases.py: one `CASE` line per `case(label, lambda: ..., expected)`; after an edit, the original code next to yours |
| `run_skill_script(skill_name="fix-loop", file_path="scripts/fixloop.py", args=["verify", "tests/test_x.py"])` | syntax check, the cases, pytest on the test file; failures labelled NEW (yours) or PRE-EXISTING; prints /tmp/notes.md |

/tmp/cases.py is written by you with one `run_command` heredoc. `case` is already defined; `expected` may be a value or an
exception class:
```
from pkg.size import parse_size
case("empty string", lambda: parse_size(""), 0)
case("unit", lambda: parse_size("10KB"), 10240)
case("bad unit", lambda: parse_size("5XB"), ValueError)
```
