# Retrospective: every variant and trick (2026-11-30)

Sources: `experiments/submissions_tracker.md`, the session 3 reports, judge results. Scores are public leaderboard
(about 60 tasks; identical bundles have scored 0.06-0.12, so one task, 0.017, is noise). Solve counts are 31B runs
re-graded locally in Docker unless marked E4B.

## 1. Scores over time

| Tag | Variant | Main idea | Public score |
|---|---|---|---|
| v1 | baseline | grep-first single agent, thinking on, 28 calls, 7 min | 0.13 |
| v2 | v2 | visible pytest exit code in verify | **0.15** |
| v3 | v3b | tool call every turn, narrow reads, small edits, syntax check | 0.13 |
| v4 | v4a | 60 calls, five-step routine, step skills, graph tools | timed out |
| v5 | v4c | v4b fitted to time (thinking 2048, 40 calls, 6 min) | 0.12 |
| v6 | v6 | analyst, two parallel fixers, selector (Agentless style) | timed out |
| v7 | v8s | public 0.22 recipe, 40 calls, 8 min | timed out |
| v8 | v8r5s | heredoc edits, hygiene, show the bug first, 5 min | **0.15** |
| v9 | v8r5s6 | same, 6 min | **0.15** |
| v10 | v8r5c | + expected-value cases | **0.15** |

Every scored variant lands at 0.12-0.15: 7 to 9 tasks of about 60. None of the differences is outside the noise.
Three submissions timed out, and each added calls, agents or minutes per task.

## 2. Tricks that worked (moved behaviour in the traces)

| Trick | Where | Evidence |
|---|---|---|
| Thinking on (4096) | v1 onwards | community study: about 50 vs 23 of 129 solved; thinking 2048 (v8t2) caused edit loops |
| Visible pytest exit code (`echo PYTEST_EXIT=$?`) | v2, v8v | v1's `; tail` always reported 0, so patches broke 20-63 tests; with v2, 1 failing test (the hidden one); v8v was the only rung at 3/8 by minute 4 |
| Edits as a Python heredoc with `assert s.count(old) == 1` | v8r2 onward | malformed calls 0.62 to 0.12 per task, content errors 2.0 to 0.12; session 3: 86 edits succeeded, 4 failed. With `edit_file`, E4B lost up to 5 calls per task to old_string misses |
| Patch hygiene (scratch only in /tmp, one submit, reply Done) | v8r2b | repeat submits 4.38 to 0 per task, no stray files in patches |
| Show the bug first, then before/after | v8r5 | 11/14 vs v7a's 9/14, every solve by minute 4, a repro before the edit in 14/14; weak control (different session) |
| Cases that state the expected value | s3r1c, v10 | each `CASE .. -> FAIL` before an edit was followed by the edit that turned it to PASS (3 of 3 solved); value-printing repros were rewritten 4-12 times instead |
| Computed `NEXT:` line at the end of a tool output | s3r2, s3r3 | obeyed 5 of 5 times on 31B, 5 of 6 on E4B |
| Fitting the time budget | all | scored at 252-262 s per task on our bench (8.4-8.7 h); timed out at 307 s and above |
| Tool call every turn, narrow reads | v3b | E4B: timeouts 5 to 2, text-only replies 14 to 9; no change at 31B |

## 3. Tricks that did not work

| Trick | Where | What happened |
|---|---|---|
| A "required" step written as a bullet | v3a | followed in 2 of 24 tasks |
| Budget rules in prose ("edit by call 12") | v1-s3 | ignored: first edit at calls 13-41 in session 3 |
| Notes file to survive compaction | s3r1c-s3r3 | read back 0 times in 67 compactions; the model re-reads files instead |
| Contract block (names, cases, scope, proposed fix) | s3r3 | written in 1 of 6 tasks |
| Before/after `git stash` command | v8r5, s3r0 | rarely or never run by 31B |
| Step skills loaded on demand | v4a | loaded in 22/24 tasks, empty patches 4 to 0, but +70 s per task: timed out |
| More calls or minutes (60 calls; 8 min) | v4a, v8s | timed out both times |
| Multi-agent pipeline (analyst, fixers, selector) | v6 | submitted untested; timed out |
| Tests-first gates (fail-to-pass before the edit) | v5, v5-skip | E4B could not carry it (1/18, 13 hit the cap); never run on 31B |
| Skill scripts with nested arguments | v7 | 31B lost `file_path` / `skill_name`; the step fired in 8 of 14 |
| Skill scripts with list arguments | s3r1-s3r3 | 31B quoted every argument on the first call in all 10 tasks that called it, then dropped the script |
| Lower temperature (0.2) | v4b | +1 task (noise); repeats a failing call verbatim |
| Smaller tool outputs | v8o | output only 10% smaller, compaction 15.0 to 15.4 calls |
| Tool trim | v8r1 | made the model write scratch scripts into the repo; resubmit loops |
| `write_file`, graph tools | v1-v8 | `write_file` never used; graph tools used in 1 task |

## 4. What we learned

1. **The channel matters more than the content.** Instructions that arrive as tool output (a verdict line, a NEXT
   line, a CASE FAIL, an assert error) change what the model does next. Instructions written as prompt sentences are
   followed only when they are a command to copy. Rules, plans, notes and contracts are mostly ignored.
2. **Tool-argument fidelity limits clever tools.** Skill scripts failed three times over (nested args, list args,
   quoted args). The one tool 31B uses reliably is `run_command` with a flat string, so every working mechanism we
   have rides on it.
3. **Time is a hard wall.** The scorer runs about 1.1-1.4x slower than our bench. Every variant that added work per
   task timed out; the scored ones stayed near 250 s per task. More time (5 to 6 minutes) did not change the score.
4. **The remaining failures are about understanding the fix, not mechanics.** The judge labels most failures
   fix_incomplete, fix_wrong_detail or misread_spec in every bundle. The model reads the right file (gold file read
   before the first edit in 6-7 of 7 tasks), then submits an under-scoped fix verified only by its own repro, or a
   fix the hidden tests check in a way the issue never states. Hygiene tricks cannot move these.
5. **Our tasks are bimodal.** On dev24 about 11 tasks are always solved and 11 never; variants only move the 2-3
   borderline ones. That is why every ladder looked like noise in solves while behaviour measures moved.
6. **Compaction is universal but a moderate tax.** About 83% of task runs compact, first around call 15-17; failed
   calls double right after it, but solve outcomes barely change.
7. **Measurement infrastructure paid off.** Kaggle's notebook grading under-counted solves (2/12 vs 6/12), so the
   local Docker re-grade was necessary; E4B is a fair proxy for mechanics but not for 31B behaviour or solves.
8. **Process.** Two untested submissions (v4, v6) and one modified public recipe (v8s) cost three slots to timeouts.
   The public 0.22 config (28 calls, 60 s command timeout, 8 min) was never submitted exactly as published.

## 5. If we continued

- Keep the stack that works: thinking 4096, heredoc edits, hygiene, visible exit code, expected-value cases, caps
  near 250 s per task.
- Put any new logic in the output of a command run through `run_command`, ending with a NEXT line. Never rely on a
  skill-script argument format.
- Aim at fix quality, the failure that remains: a check against under-scoped fixes before submit (for example, run
  the closest existing test file and re-read the issue's exact wording), or LoRA on clean trajectories. Prompt
  hygiene has reached its limit.
