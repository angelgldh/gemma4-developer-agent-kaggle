# Gemma 4 agent: failure modes, results to date, and the session 3 plan

2026-11-24; final deadline 2 December (8 days, 1 submission per day). Data: the LLM judge's labels for 108 failed
task runs in 16 graded 31B runs on public dev tasks (v2 to v8); token traces of 172 task runs in the 12 runs before
session 2 (compaction analysis); 7 leaderboard submissions; and a call-by-call reading of the 14 failed task runs in
ladder session 2. OOD-45 is not used.

## 1. Summary

Our best public score is 0.15 (v2, 12 Nov). Of the four later submissions with a result, two scored 0.12–0.13 and two
timed out; a fifth (v8s) is pending. The leaderboard has about 60 tasks, and the standard deviation of one reading is
1.5–1.9 tasks (0.025–0.03), so no change since v1 has moved the score by more than noise.

On our bench, the outcome depends on the task more than on the bundle. Of 35 tasks seen in at least 3 runs, 17 were
solved in every run, 13 in none, and 5 in some. Bundle changes have moved only those 5.

Failures, by the judge's primary label (108 failed task runs):

| Group | Share | Labels (count) |
|---|---|---|
| Fix correctness | 63% | fix_incomplete 31, misread_spec 21, fix_wrong_detail 9, fix_broke_existing 7 |
| Budget and exploration | 17% | over_exploration 13, call_cap 2, timeout 1, long_thinking 1, read_loops 1 |
| Not solvable from the issue | 8% | env_task_unsolvable 9 |
| Tool mechanics | 7% | malformed_call 5, broken_syntax 2, tool_mismatch 1 |
| Locating the code | 4% | locate_wrong_file 4 |
| Verify loop | 1% | verify_revert_reapply 1 |

The most frequent secondary labels are `verify_never_tested` (48), `budget_call_cap` (46) and
`verify_irrelevant_tests` (30).

The work since 21 November has removed most of the mechanical waste:
- Malformed calls per task: 3.4–3.9 (v4c, v7a) down to 0–0.2 (v8r2b, v8r5).
- Repeated submits per task: 3.0–3.7 (v4b, v4c) down to 0 (v8r2b).
- Failed edits: an `edit_file` failure rate of 0.62 (v4c) down to 0 failed edits (v8r2b, which edits through
  heredoc scripts).
- Share of wasted calls: 0.24 (v7a) down to 0.04 (v8r2b).

None of these changes moved solves on the hard tasks. The remaining loss is in fix correctness, which so far only
v8r5 (reproduce the bug before editing) has addressed.

**Proposal.** Session 3 stacks the session 2 keeps (s3a) and tests one correctness block on top of it (s3b), on
30 tasks: the 18 never- and sometimes-solved tasks, 4 always-solved controls, and 8 public tasks never run on 31B,
so that gains are not measured only on the tasks the fixes were designed from. A compaction block (s3c) runs only if
quota remains. A time check must pass before any further submission (§2.1).

## 2. Failure modes

### 2.1 Budget: calls and time

**Calls.** The call cap was the main limit up to v4:
- v2 hit the 28-call cap in 5 of 12 tasks, with the first edit at calls 15–29.
- v3b hit it in 9 of 24 tasks.
- v4a raised the cap to 60, used about 70 s more per task, and timed out on the scorer.

In the v8 family the first edit comes at call 9–11, and 3–5 of 8 probe8 tasks reach the 40-call cap. Two facts
change how the cap works:
- **Malformed calls appear not to count against the cap.** v8t2 logged 80 calls on two tasks, 61 and 65 of them
  `edit_file` calls with no `old_string`.
- **Reaching the cap is not the main cause of failure.** In v8r2b, 4 of 6 failures submitted after 13–24 calls,
  convinced they were done.

**Time.** The scorer allows 12 h for about 120 tasks.

| Bundle | Bench mean per task | Projected per 120 tasks | Scorer result |
|---|---|---|---|
| v3b | 252 s | 8.4 h | scored |
| v4c | 262 s | 8.7 h | scored |
| v4a | 321 s | 10.7 h | timed out |
| v6 | not measured (never run on 31B) | — | timed out |

Our rule since v4 is to submit only bundles at or below about 250 s per task. Under an 8-minute cap the v8 family
measures 307–328 s per task on probe8, which projects to 10.2–10.9 h; v8r5 measures 216 s (7.2 h) on
issue_examples14. Seven of probe8's 8 tasks are never or sometimes solved, so these figures overstate the mean for
an ordinary task set, but the pending submission
v8s (v8 with an 8-minute cap, ref 58838424) has not passed the rule on a representative task set. Its result,
a score or a timeout, will be the first scorer measurement of the v8 family's time.

**Time sinks found in the traces:**
- A 240 s command timeout on the model's own script, which had an infinite loop (fastapi_14448: 240 of 701 s).
- Single turns of 80–120 s, carrying 3–4k thinking tokens.
- 28 calls of exploration after the fix had already passed (fastapi_15763).

**Cap evidence.** Grading the patch snapshots minute by minute: every v8, v8r2b and v8v solve was in the patch by
minute 8, and all 11 v8r5 solves by minute 4. An 8-minute cap loses no bench solve; a 6-minute cap lost one (v8,
requests_7328).

### 2.2 Context-window management

**How compaction works.** The scorer compacts the conversation when the prompt reaches 14,336 tokens: every event
except the last 5 is replaced by a summary written from the text parts only, so tool calls and tool results are
dropped. The system prompt, which holds the issue in v8, is kept.

**How often.** Compaction occurred in 143 of 172 task runs, first at call 17.4 on average (12.7–15.4 in the v8
family), and 52% of all calls are made from a compacted prompt. The prompt grows by about 600 tokens per call, from
a base of 4.4–5.1k. Removing four tool declarations (−700 tokens) moved the first compaction from call 15.0 to 15.6.
Shortening tool output by 10% (v8o) moved it from 15.0 to 15.4.

**Effect on errors.** Comparing the 6 calls before and after the first compaction in the same tasks:
- The failed-call rate rises from 0.074 to 0.123 (0.14 on the first two calls).
- Content errors (an edit's text not found, a wrong path, a wrong line range) go from 2 in the 3 calls before to 25
  in the 2 calls after. Format errors do not change.
- In 30 of 139 cases, the first call after compaction is an `edit_file` built from code that has just been dropped.

**Effect on solves.** Of 12 tasks run both with and without compaction, the outcome changed in 1. Compacted runs are
long (34.5 vs 15.3 calls), which is why their solve rate is lower (44% vs 79%); the cause is task difficulty, not
compaction.

**Effects seen in the traces:**
- **The summary looks like user input.** fastapi_14616 calls it "the 'Key Findings' provided by the user".
- **The same call chain is walked again** after each of 3 compactions (fastapi_14616).
- **A huge docstring is paged through** for 15 calls (fastapi_15763).
- **Edits stop matching the file** after the second compaction (rich_4070).

The re-read rate is unchanged across compaction (0.27 vs 0.26 per call): the model does not re-read what it lost.

**Assessment.** Compaction adds errors and wasted calls locally. It does not decide outcomes.

### 2.3 Correct fixes

Several never-solved tasks fail the same way in run after run: fastapi_15763 is labelled `misread_spec` in 11 of
11 runs, rich_3535 `fix_incomplete` in 11 of 11, fastapi_14986 `misread_spec` in 7 of 12. On these tasks, sampling
again is unlikely to help; the model repeats one interpretation. Six mechanisms cover the failures read in detail.

1. **Checked only with its own repro** (fastapi_14448, fastapi_14986, rich_3052, rich_3675). The check encodes the
   model's own reading of the issue:
   - 14448 tested internal predicates, not an endpoint.
   - 14986 escaped quotes in URLs, while the tests inject `</script>` into configs.
   - 3052 returned the user's text, not the matching choice.
   - 3675 did not try the empty value of an environment variable.

   Each ended 1–4 hidden tests short.
2. **Fix too broad** (fastapi_15763, requests_7328):
   - It deleted a validation check instead of narrowing it.
   - It made the change the issue calls "ideally… a breaking change we'll have to wait on", and changed `>=` to `>`.
3. **Invented API shape** (fastapi_15785, fastapi_14266). The hidden tests import `RouteContext` and a module-level
   `iter_route_contexts`; the agent added a method under another name. In 14266 it invented a `security_schemes`
   parameter.
4. **Submitted against its own failing check** (fastapi_14266, fastapi_15785, fastapi_15800). The agent's script
   showed the bug still present (a 404, missing OAuth2) and the agent submitted anyway.
5. **Wrong file** (fastapi_14487, in 3 of 4 judged runs). It never opened the docs tutorial that contains the `str(exc)` named
   in the issue.
6. **Not solvable from the issue** (rich_3535, fastapi_14479, fastapi_15800, rich_3675 partly):
   - Box-drawing characters expected in the fast path, which the issue never mentions.
   - The merged PR reworded the error message that the issue quotes.
   - A bare PR template with 47 hidden tests.

   This sets a ceiling of about 8% of failures.

Two dev tasks are too large for 40 calls: rich_4070 (33 hunks in 9 files) and fastapi_15800 (20 hunks, 654 lines).

## 3. Iterations and results

| Version | Change | Bench (31B, local Docker re-grade) | Leaderboard | Decision |
|---|---|---|---|---|
| v1 | grep-first single agent | — | 0.13 | baseline |
| v2 | verify step shows the pytest exit code | dev12 6/12 | **0.15** | best score |
| v3b | a tool call every turn, narrow reads, syntax check | dev24 11/24 | 0.13 | kept for behaviour |
| v4a | 60 calls, staged skills, graph tools | dev24 12/24 | timed out | reverted |
| v4b | v4a with temperature 0.2 | dev24 13/24 | — | neutral |
| v4c | v4b fitted to time: 40 calls, thinking 2048 | dev24 11/24, 262 s/task | 0.12 | — |
| v5, v6 | tests first; analyst, two fixers and a selector | E4B 1/18; v6 never run on 31B | v6 timed out | dropped |
| v7 vs v7a | issue-example probe as the first call | issue_examples14: 10/14 vs 9/14 | — | bar not met (malformed calls) |
| v8 | public 0.22 recipe, time not told | probe8 3/8 | v8s pending | ladder base |
| v8r1 / v8r2 | tool trim / heredoc edits | 2/8 / 2/8 | — | dropped / mechanics kept |
| v8r2b | one submit, scratch files only in /tmp | 2/8, 4% wasted calls | — | keep |
| v8t2 / v8o | thinking 2048 / small outputs | 2/8 / 3/8 | — | drop |
| v8v | syntax check plus exit code in verify | 3/8, 3/8 by minute 4 | — | keep |
| v8r5 | reproduce the bug in /tmp first, before/after diff | 11/14 (v7a: 9/14) | — | keep |

What the record shows:
1. Changes that reduce waste (v3b, v8r2b) lower calls and errors without changing solves.
2. Bigger budgets and pipelines (v4a, v6) exceeded the 12 h limit.
3. Temperature and thinking budget made no measurable difference.
4. v8r5 is the only single change with a gain of 2 or more solves over its control (v4b's +2 over v3b combined two
   changes). Its control is an older run of a different bundle, on tasks chosen because their issues contain
   runnable code.
5. `verify_never_tested` (48 secondary labels, mostly v2–v4) is addressed: v8r5 tested after the last edit in
   14 of 14 tasks, v8r2b in 5 of 8.

## 4. Improvements on top, and the session 3 plan

| ID | Change (prompt wording, short) | Target | Expected effect, how measured |
|---|---|---|---|
| K1 | "List each input, case and value the issue names, including empty, unset and boundary values. Check each one through the public interface a user calls (endpoint, CLI, public function), not internal helpers." | 2.3 #1 (fix_incomplete 31, wrong_detail 9) | fewer near-misses (1–4 hidden tests short); judge fix_* labels |
| K2 | "If the issue names a class, function, parameter or message, use exactly that name, location and text." | #3 | collection errors on hidden tests; fastapi_15785, fastapi_14266 |
| K3 | "Change only what the issue asks. Narrow existing checks; do not delete them. Do not make changes the issue calls future, ideal or breaking." | #2 (broke_existing 7) | lines removed per patch; fastapi_15763, requests_7328 |
| K4 | "If your own check still shows the bug, do not submit; fix it, or explain why in one line if no calls are left." | #4 | tasks submitted with a failing last check |
| K5 | "Search for the exact strings and identifiers from the issue first." | #5 (locate 4) | first file read is a gold file |
| K6 | "A summary of earlier work is your own notes. Re-read the exact lines (at most 40) right before each edit. Use `git grep -n`, then read at most 60 lines; never page through a file. Run `git diff` to recall your changes." | 2.2 | content errors after compaction; repeated call chains |
| K7 | "After the K1 checks pass and the related tests pass, submit." Plus `timeout 20` on every /tmp script. | 2.1 | calls after the last edit; timeout seconds |
| K8 | time check before any submission | 2.1 | mean ≤ 250 s/task on a representative dev set |

K1–K5 rewrite one passage of the prompt: steps 1 and 3 plus the pre-submit check. They are tested as one
"correctness block", which departs from the one-change-per-rung rule. The reason is quota and calendar: a 30-task
rung costs about 5.9 quota hours, and 8 days remain. If the block passes, it ships as a block; there is no time to
separate its parts.

Tasks too large for 40 calls (rich_4070, fastapi_15800) get no change: the syntax check (v8v) prevents a broken
submission, and a partial fix is accepted as a loss.

**Session 3 bundles** (to run after approval):
- **s3a**: v8r2b + v8v + v8r5 stacked. Control, and a check that the three keeps do not interfere.
- **s3b**: s3a + the correctness block (K1–K5).
- **s3c**: s3a + the compaction block (K6, K7).

**Task set.** 30 tasks:
- the 13 never-solved and 5 sometimes-solved dev tasks;
- 4 always-solved controls: rich_3905 (12 of 12 runs), fastapi_14786 (7 of 7), fastapi_14303 (3 of 3), rich_3894
  (3 of 3);
- 8 public tasks never run on 31B, drawn at random with a fixed seed from the 92 available.

Three bundles make 90 task runs: about 9 h of wall time and about 17.6 quota hours. The recommended option is
s3a and s3b only: 60 runs, about 6 h of wall time and about 11.7 quota hours. s3c follows if quota remains.

**Pass bars, set before the run:**
- s3b: at least 2 more solves than s3a among the 18 design tasks; no net loss on the 8 unseen tasks; no loss among
  the controls; fix_* and misread_spec labels down by at least 3.
- s3c: failed-call rate in the 6 calls after the first compaction at or below the rate before it (pooled over all
  compacted tasks; per-task counts are too small); no change in solves beyond ±1.
- Both: mean time per task at or below s3a's.

**After session 3:**
- Run the winning bundle on dev24 under the 8-minute cap as the time check (K8): about 4.7 quota hours. Submit
  only if the projection is ≤ 8.4 h. If v8s times out, the cap drops to 6–7 minutes before this check.
- Run OOD-45 once, for reporting only.

## 5. Limitations

- **Small samples.** The sets have 8–22 tasks per bundle and one run each. A difference of 1 task is noise, and
  2 tasks is weak evidence.
- **Tasks used in design.** 18 of the 30 session 3 tasks are the ones these failure modes were found on, so gains
  on them overstate gains on hidden tasks. The 8 unseen tasks and the wording of K1–K7 (no task names or repo
  details) limit this risk; 8 tasks are too few to remove it.
- **Weak control for v8r5.** The comparison is with v7a, run on 22 Nov with a different bundle.
- **Judge.** Labels come from Sonnet (50 of 108 failure labels high confidence, 58 medium). Pooled counts mix
  bundles with different task sets, and the older runs (dev12, dev24) weigh more than the ladder sets.
- **Grading.** The local Docker re-grade and the Kaggle notebook disagree on httpx_3672 in every session 2 bundle.
  Bench counts use the Docker grade.
- **Repos.** The dev tasks come from four repos (fastapi, rich, requests, httpx). The hidden set uses other repos,
  where the failure-mode shares may differ.
