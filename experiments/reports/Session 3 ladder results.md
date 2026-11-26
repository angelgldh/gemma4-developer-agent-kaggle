# Session 3 ladder results (L2, Kaggle 31B, s3mix8)

Run: ladder notebook version 3 (pushed 2026-11-25 02:37 UTC, finished 2026-11-26 08:43 UTC). Re-graded locally in
Docker (final patch and the snapshots at minutes 4, 6, 8, 10, 15). Leak audits clean for all five bundles. LLM judge
on every bundle. Design and pass bars: `Session 3 implementation design.md` §7.4.

## Infrastructure failure: 7 of 40 task runs lost
From `fastapi_14616 / s3r1` on, the model server stopped answering. Each of those runs reached the 15-minute ceiling
with zero model calls and an empty trace: fastapi_14616 for s3r1, s3r2, s3r3 and rich_3052 for all five bundles.
They say nothing about the bundles. Comparisons below use the **6 tasks every bundle ran**.
Backlog: the ladder notebook should health-check the model server between tasks and restart it.

## Results on the 6 common tasks

| Bundle | Solved | by min 4 | by min 6 | by min 8 | Mean s/task | Mean first edit call |
|---|---|---|---|---|---|---|
| s3r0 stacked prompt | 3 | 2 | 2 | 3 | 377 | 18.3 |
| s3r1c copy-paste commands | 2 | 2 | 2 | 2 | 427 | 22.2 |
| s3r1 skill script | 3 | 2 | 2 | 3 | 474 | 20.2 |
| s3r2 + clock and NEXT | 4 | 0 | 2 | 3 | 406 | 20.0 |
| s3r3 + contract and examples | 3 | 2 | 2 | 3 | 482 | 18.5 |

fastapi_14616 (s3r0 and s3r1c only): solved by both.

Per task (minutes 4/6/8/10/15, `*` = final patch solved):

| Task | s3r0 | s3r1c | s3r1 | s3r2 | s3r3 |
|---|---|---|---|---|---|
| fastapi_5077 | ..... | YYYYY* | YYYYY* | .YYYY* | ..YYY* |
| rich_4070 | ..... | ..... | ..... | ..... | ..... |
| requests_7328 | YYYYY* | ..... | ..YYY* | ....Y* | YYYYY* |
| fastapi_9425 | YYYYY* | YYYYY* | YYYYY* | .YYYY* | YYYYY* |
| fastapi_14962 | ..... | ..... | ..... | ..... | ..... |
| fastapi_14459 | ..YYY* | ..... | ..... | ..YYY* | ..... |

Each bundle solves a different subset: the run-to-run variance is larger than any rung effect on 6 tasks.

## Pass bars (pre-registered, §7.4)

| Bundle | Bar | Measured | Verdict |
|---|---|---|---|
| s3r0 | repeat submits ≈0, tested after last edit ≥5/8, solves ≥3/8 | 0, 5/8, 4/8 | **pass** |
| s3r1c | empty errors ≈0; CASE FAIL before edit ≥ R0+2; solves ≥ R0−1 | 0 (R0 0.62/task); 1 (2 counting a model-made format) vs 0; 3 vs 4 | fail (CASE bar) |
| s3r1 | verify called ≥6/8; malformed ≤0.2/task | verify in 1 task | **fail** |
| s3r2 | mean s ≤ R1×0.8; NEXT obeyed ≥70% | NEXT shown in 1 task, not obeyed | **fail** |
| s3r3 | judge fix-quality −2; contract ≥6/8 | contract written in 1 of 6 | **fail** |

## Why the script rungs failed: the call interface, not the idea
- 31B wrapped the arguments in literal quotes: `args=['"start"', '"get_typed_signature"']`, and often
  `file_path='"scripts/fixloop.py"'` (harness error: script not found). Of the 18 script-bundle task runs, 8 never
  called the script (one only called `load_skill`); **all 10 that did quoted the arguments on the first call**.
- After a usage line or a tool error, it retried once at most, then dropped the script for the rest of the task.
- When `start` did run, it was often given a phrase from the title ("None return type", "Response self-reference in
  redirect history"), which greps to 0 hits.
- So `repro` ran in 1 task and `verify` in 2 across the three script bundles. NEXT lines appeared in 1 task (s3r2) and
  5 lines in s3r3, where they were obeyed.
- E4B (L1b) made the same kind of mistake in a different shape (nested lists). Tool-argument fidelity on this stack
  is the limiting factor for script-based scaffolding.

## What did work
- **s3r1c's cases template is used by 31B** (cases written in 5 of 7 tasks). When it showed a FAIL before the edit
  (fastapi_9425, fastapi_14616), the model fixed exactly that and both were solved (FAIL → PASS visible in the trace).
  When it did not (cases printing raw values, no expectation), it cost calls: judge `explore_over_exploration` +3.
- **Empty error messages are gone** in every new rung (0 vs 0.62 per task in s3r0).
- **Localization is not the problem**: a gold file was read before the first edit in 6-7 of 7 tasks and the first edit
  was in a gold file in 5-6 of 7, for every bundle.

## Where the budget goes
- The first edit comes at call 18-22 of 40 on average, with about 2 compactions per task. Most runs write several
  /tmp repro scripts before editing (up to 8 in a task) and run pytest in only 2-3 of 6 tasks.
- The before/after `git stash` command in s3r0 was never used.
- Judge (primary labels, all bundles): resolved_near_cap and resolved_inefficient on most solves,
  explore_over_exploration and fix_wrong_detail / fix_incomplete on most failures; `fixable_by` is mostly prompt and
  budget, rarely skill.

## For LoRA (step-level)
The weak steps are not locating the file but (1) turning the first look into a decisive edit sooner, (2) getting the
detail of the fix right (fix_wrong_detail / fix_incomplete on fastapi_14962 and rich_4070 in every bundle), and (3)
emitting well-formed tool arguments. (3) is a cheap, checkable LoRA target: every trajectory gives labelled examples.

## Decisions
- Keep **s3r0** (passes its bars; fastest; ties or beats the script rungs). Drop s3r1, s3r2, s3r3 as built.
- s3r1c: not kept as a whole; its cases template (when it states an expected value) is the one mechanism with
  direct evidence of helping. Carry it into the next candidate with the expectation made mandatory.
- Session 4 for scripts only if the interface is fixed first: strip quotes inside the script, accept a missing or
  wrong subcommand, grep each word of a phrase, and show the call in the prompt as a copy-ready line without
  quoted placeholders. A cheap check: one local E4B run plus a 31B check of the first call.

## Submission
No session 3 bundle has evidence of beating the submitted v8 (v8r5s, 5-minute cap, score pending). Recommendation:
**do not submit a session 3 bundle now**; wait for the v8 score. L3 (timing on dev24) is only worth running for a
candidate that differs from v8 in a way these runs support (s3r0 + mandatory-expectation cases).

## Mechanism deep dive (trace by trace, 33 task runs)
- **s3r2's 4 solves do not come from the clock or NEXT**: its script calls failed on 3 of 4 tasks, and NEXT appeared
  once (requests_7328: "search again with a shorter name", followed by a better grep). fastapi_14459 was solved with
  the only edit at call 39 of 40.
- **NEXT lines are followed when they appear** (5 of 5 in s3r2/s3r3: re-grep, read the named file, submit). One was
  harmful: the closest test was `tests/utils.py` (a helper; `inline_snapshot` missing), verify got exit 2, and the
  "could not run counts as pass" rule said submit (fastapi_5077 s3r3; solved anyway).
- **`start` with a dotted name or a phrase finds nothing** (`Session.send`, "None return type"): grep -F on the whole
  string. When it got a plain function name it found the right file, and the HISTORY list was shown, but no
  `git show` followed.
- **Expected values decide whether a repro helps.** Repros that print values ("Success!", JSON dumps) were rewritten
  4-12 times before the first edit (fastapi_14459, fastapi_5077, requests_7328). Cases with an expected value printed
  FAIL and were followed by the edit that turned them to PASS (fastapi_9425 in s3r1c and s3r2, fastapi_14616 s3r1c).
  31B also misuses `/tmp/cases.py` as a free-form script (its own "PASS" prints) when the template is not enforced.
- **The heredoc edit pattern works on 31B**: about 65 successful edits against 4 assert failures (E4B, which used
  `edit_file`, lost up to 5 calls per task to old_string misses).
- **The notes file is never read back** after a compaction (0 `cat /tmp/notes.md` in 67 compactions); the model
  re-reads files instead (4-5 lost re-reads per task).
- **The before/after `git stash` command is never used**, and pytest runs in 2-3 of 6 tasks per bundle.
- **Verify pushed 31B to write a test file in tests/** (s3r1 fastapi_5077, deleted before submit) because it wants a
  test path; its NEW / PRE-EXISTING split misread that untracked file as pre-existing (git stash keeps untracked
  files).
- **The "edit by call 12" rule is ignored**: first successful edit at calls 13-41 on every task but rich_4070.
- rich_4070 (multi-file import refactor) is unsolved everywhere and says little about mechanisms.
