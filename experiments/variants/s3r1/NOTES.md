# s3r1 = R1: the same logic as skill scripts (ladder session 3)

- Parent: s3r0. Sibling of s3r1c.
- Change (one, "bookkeeping in scripts"): `skills/fix-loop/scripts/fixloop.py` (start / repro / verify, short list
  args only); the prompt's locate, show-the-bug and verify steps call it. verify adds NEW vs PRE-EXISTING (failing test
  rerun on the original code) and prints /tmp/notes.md, which the script fills itself. Flags CLOCK, NEXT_RULES,
  PLAYBOOK all off. Carries C4, C10.
- Why: rules written as sentences are followed in 9-105 of 218 runs; a script does the steps the same way every time.
  Risk: v4 skills were optional and used ~1 call in 7; here they are the written steps (no alternative given).
- Pass bar (vs s3r1c and s3r0): fixloop verify called in >= 6/8 tasks; malformed calls per task <= 0.2; empty-error
  outputs ~0; solves >= s3r0 - 1.
