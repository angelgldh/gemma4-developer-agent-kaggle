# v8o = keep tool output small (ladder session 2, R4)

- Parent: v8 (R0).
- Change (one): a "Keep Tool Output Small" section: read ranges of at most 100 lines, never re-read a range,
  `git grep -n -m 20`, `| head -50` / `| tail -30`, quiet pytest with `--tb=short | tail -30`.
- Why: session 1 runs peak at ~14-15k prompt tokens, right at the 14,336-token compaction threshold reported for the
  scorer (compaction drops all tool results; after one compaction the odds of solving halve, Mobassir). SWE-agent:
  a 100-line window beat the full file (18.0% vs 12.7%); mini-swe-agent truncates long outputs to head + tail.
  Glass Box found output caps alone neutral on solves.
- Pass bar (probe8, vs v8): mean max prompt tokens -15% or more; mean tool output chars lower; re-reads per task
  lower; solves >= 2.
