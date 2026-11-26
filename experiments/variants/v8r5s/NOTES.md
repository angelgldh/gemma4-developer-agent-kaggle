# v8r5s = v8r5 with a 5-minute cap (submission v8, 2026-11-25)

- Parent: v8r5 (session 2 keep: show the bug first + before/after diff; 11/14 on issue_examples14 vs v7a 9/14).
- Change (one): `max_time_minutes` 30 (ladder ceiling) -> 5. Prompt, tools, 40 calls and sampling unchanged.
- Why: session 2 snapshots: every solve of v8r2b, v8v and v8r5 had landed by minute 4 (solved at minute 4 = final).
  Time projection for 120 tasks (session 2 durations capped at 5 min): 6.3 h on v8r5's tasks, 8.6-9.1 h on
  probe8-like tasks. Past runs projected the same way: v3b 8.4 h and v4c 8.7 h scored; v8s 10.2-10.9 h and v4a 10.7 h
  timed out. 5 min is a moderate timeout risk (chosen by the user over 4 min); 4 min would project 7.3 h at most.
- Submitted while ladder session 3 runs; the session 3 winner replaces it after the L3 timing check.
