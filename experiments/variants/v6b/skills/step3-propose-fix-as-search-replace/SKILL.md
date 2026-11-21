---
name: step3-propose-fix-as-search-replace
description: Fixers. The exact file format for a candidate fix (SEARCH/REPLACE blocks in /tmp/cand_NAME.sr) and the rules that make it apply cleanly and keep existing behaviour.
---

# Propose a candidate fix as SEARCH/REPLACE blocks

You do not edit /workspace. You write your fix to `/tmp/cand_<your name>.sr`; the selector applies and tests it.

## Format (one block per change; every block starts with its own FILE line)
```
cat > /tmp/cand_minimal.sr << 'SR_EOF'
FILE: path/to/file.py
<<<<<<< SEARCH
exact lines copied from the file
=======
the new lines
>>>>>>> REPLACE
FILE: path/to/other.py
<<<<<<< SEARCH
...
=======
...
>>>>>>> REPLACE
SR_EOF
```
- Paths are relative to the repository root.
- SEARCH must be copied **verbatim** from a `read_file` you just did (same indentation, same quotes, no line numbers)
  and must match **exactly once** in the file: include one or two surrounding lines if needed to make it unique.
- Keep each block small: the lines you change plus a line of context.
- To add code, SEARCH an existing anchor line and REPLACE it with the anchor plus the new lines.

## Keep contracts (hidden tests check existing behaviour too)
- Keep exception types, public names, signatures and return types unless the task changes them.
- Before removing an import or helper, `git grep -n` its other uses.
- Do not call library functions you are not sure exist; follow the style and Python version of the surrounding code.
- Keep async functions async. Never touch tests or test configuration.

## Done when
`cat /tmp/cand_<name>.sr` shows well-formed blocks. Reply with one line describing the candidate.
