# s3r1c = R1c: the new error and memory logic as copy-paste commands (ladder session 3)

- Parent: s3r0. Sibling of s3r1 (same logic, delivered as skill scripts).
- Change (one, "error visibility + notes, as commands"): the show-the-bug step becomes a /tmp/cases.py template with a
  `case()` helper (CASE lines, repr(e) and the raising line); the before/after diff runs the cases; the verify command
  also prints the first failing test's short traceback, appends a line to /tmp/notes.md and prints the notes; one line
  "a summary of earlier work is your own notes" (C4).
- Why: 63 of 514 /tmp script runs printed an empty error (own try/except on a bare AssertionError); only 49 of 149
  pytest runs showed assertion detail (v8v prints FAILED lines + tail 5).
- Pass bar (vs s3r0): empty-error outputs ~0; tasks with a CASE FAIL before the first edit >= s3r0's repro-shows-bug
  tasks + 2; solves >= s3r0 - 1.
