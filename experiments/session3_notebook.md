# Session 3 notebook: candidate changes and the evidence behind each

Running list of what goes into ladder session 3. One row per candidate: the failure it targets, the evidence (run and
task), the planned wording or mechanism, and how we will measure it. Results go to `submissions_tracker.md`; this
file only collects inputs. Dates are when an item was added.

## Base (decided 2026-11-24)
Stack the session 2 keeps: **v8r2b** (one submit, scratch files only in /tmp, clean-up before submit) + **v8v**
(syntax check + visible `PYTEST_EXIT`) + **v8r5** (show the bug in /tmp first, before/after diff).
Dropped: v8t2 (thinking 2048: two 60+ call `edit_file` loops, slower), v8o (output -10%, compaction unchanged).

## Failure patterns seen in session 2 traces (2026-11-24; 14 failed task runs of v8r2b, v8v, v8r5)
| # | Pattern | Cases | Evidence |
|---|---|---|---|
| P1 | Fix too narrow, submitted early with budget left; verified only with its own repro | 5 | fastapi_14448 (x2: tested internal predicates, not an endpoint), fastapi_14986 (x2: escaped URL quotes, not `<`/`>` in configs), rich_3052 (returned user text, not the canonical choice) |
| P2 | Fix too broad: deleted a check, or did the change the issue defers | 3 | fastapi_15763 (x2), requests_7328 v8r2b |
| P3 | Hidden test asks for what the issue does not say | 3 | rich_3535 (x2), fastapi_14479: not fixable by prompt |
| P4 | Task too big for 40 calls; broken file submitted | 2 | rich_4070 (x2): IndentationError (v8r2b), removed imports (v8v) |
| P5 | Debugging loop across compactions | 1 | fastapi_14616: same 3-file chain walked 3 times |
| P6 | Compaction summary read as user input | - | 14616 call 25: "the 'Key Findings' provided by the user" |
| P7 | Paging through a big file after compaction | - | 15763 v8r2b calls 22-38 |
| P8 | Wandering after the fix already passed | - | 15763 v8r2b: 28 calls after the last edit |
| P9 | Long command timeout from own script | - | 14448 v8r2b: 240 s of 701 s |
| P10 | Edits from code that compaction dropped | - | 30/139 first post-compaction calls are edit_file; content errors x6 right after compaction |

## Candidates
| ID | Change | Targets | Wording / mechanism (draft) | Measure |
|---|---|---|---|---|
| C1 | Check against the issue before submit | P1 | list every input / case the issue names; run each through the public API (endpoint, CLI, public function), not internals | hidden-test near-misses; judge `fix_incomplete`, `understand_misread_spec` |
| C2 | Minimal change rule | P2 | narrow existing checks, never delete them; do not implement what the issue calls future / ideal / breaking | judge `fix_broke_existing`; removed-line count |
| C3 | Stop rule | P8 | when the repro shows the fix and the related tests pass, go to submit | calls after the last edit |
| C4 | Compaction note | P5, P6, P7, P10 | "a summary of earlier work is your own notes; re-read the exact lines (<= 40) before each edit; `grep -n` then read <= 60 lines, never page through a file" | content errors after compaction; re-walked chains |
| C5 | Syntax check before submit | P4 | already in v8v; make sure it runs even on the last call | broken patches |
| C6 | `timeout 20` on scratch scripts | P9 | already in v8r5 for repro; extend to every python /tmp run | timeout seconds |
| C7 | Re-read right before edit | P10 | (from compaction analysis) | edit_file content errors |

## Added 2026-11-24 after the deep dive over v2-v8 (judge labels on 108 failed task runs; see
## experiments/reports/Failure modes and session 3 plan.md, which renumbers the candidates K1-K8)
| ID | Change | Targets | Evidence |
|---|---|---|---|
| C8 (K2) | use exactly the names, location and text the issue gives for a class, function, parameter or message | invented API shape | fastapi_15785 (hidden tests import `RouteContext`), fastapi_14266 (invented `security_schemes`) |
| C9 (K4) | do not submit while your own check still shows the bug | submitting against a failing check | fastapi_14266, fastapi_15785, fastapi_15800 |
| C10 (K5) | search for the exact strings and identifiers from the issue first | wrong file | fastapi_14487 (3 of 4 judged runs) |
| C11 (K1 addition) | include empty / unset / boundary values in the case list | edge-value semantics | rich_3675 (empty TTY_COMPATIBLE) |
| C12 (K8) | time check on dev24 under the 8-minute cap before any submission; v8 family projects 10.2-10.9 h on probe8 | 12 h limit | v4a timed out at 10.7 h; v8s pending |
| T1 | session 3 task set: 13 never + 5 sometimes solved + 4 controls + 8 never-run public tasks (fixed seed) | overfitting to design tasks | 92 public tasks never run on 31B |

Grouping for session 3: s3a = stack (v8r2b + v8v + v8r5); s3b = s3a + correctness block (C1, C2, C8, C9, C10,
C11); s3c = s3a + compaction block (C3, C4, C6, C7), only if quota remains.

> 2026-11-25: built as ladder session 3 (s3r0, s3r1c, s3r1, s3r2, s3r3). Bundles, test levels and the mapping of
> C1-C12 to rungs: `experiments/reports/Session 3 implementation design.md` §7 and the bundles' NOTES.md.

## Session 3 design (2026-11-25; supersedes the grouping above where they differ)

### Goal and path (user's plan)
1. Write the target process (below) as the system prompt: a strong baseline and, later, the teacher for LoRA traces.
2. Exhaust prompt-level and config-level tricks in three pillars: budget, context window, correct fixes.
3. Before any submission, verify (a) it does not time out and (b) it solves more than the current reference.
4. Then LoRA adapters on the steps the model still does badly (per-agent `adapter:` makes this per phase).
Status 2026-11-25: v8s (8 min / 40 calls) **timed out** on the scorer (ref 58838424, no score), like v4 and v6.
The 8-minute "hard limit" in the target process below is therefore wrong; the cap is re-chosen from the time check.

### Target process v2 (2026-11-25; the system prompt's backbone; v1 had no test reading, history, proposed fix,
### case format or failure reason)
| Step | Calls | What the agent does | What persists | Tricks (rung) |
|---|---|---|---|---|
| 0 Contract | 0 (text) | writes NAMES (exact, from the issue), CASES (each input incl. empty / None / boundary, with the expected result), OUT OF SCOPE ("ideally", "later", "breaking"), PROPOSED FIX (if the issue gives one) | the reply text (compaction keeps text); `CONTRACT` in notes (R4a) or `{contract}` (R4b) | K1, K2, K3, X2 (R2); M1 (R4a); S1 (R4b) |
| 1 Locate | 1-4 | one batched command: `git grep -n` the exact strings; `find tests -name "*<module>*"`; `git log --oneline -n 10 -- <file>`. Then read <= 60 lines of the source hit and <= 60 of the closest existing test; `git show` one commit only if it looks like the same kind of fix. Ends with `LOCATION: file:line, function; TEST: path` | LOCATION line | K5, X1 (R2); X4 (R3) |
| 2 Show the bug | <= 2, by ~6 | `/tmp/repro.py` calls the code the way the existing test does (TestClient, Console, public function); one `CASE` line per contract case: `expected .., got .. -> PASS/FAIL`, exceptions as `repr(e)`; run with `timeout 20 ... 2>&1 \| tail -n 40`. Symptom seen -> go; not after 2 tries -> continue from reading | CASE lines | A5 (R0); T4, T5 (R0); M3, X1 (R2) |
| 3 One minimal edit | by ~10 | re-read <= 40 lines; start from the issue's proposed fix if any; one heredoc replace asserting one match; narrow checks, never delete; nothing out of scope | `TRIED` line in notes (R4a) | A2 (R0); K3, K6, X2 (R2) |
| 4 Verify | 2-3 | one command: syntax check -> repro on original and patched code -> closest test file -> `PYTEST_EXIT`; on 1, the first failure with `-x --tb=short`, tail 30. Gate: all PASS + exit 0 -> step 5; otherwise one repair round (max 2) back to step 3; still failing with the budget nearly out -> submit with one line on what is broken | verdict; notes printed back (R4a) | A4, A5 (R0); X3, K4, K7 (R2); M2 (R4a) |
| 5 Clean submit | 2 | `git status --short`, delete strays, one `submit_patch`, reply `Done` | | A1 (R0) |
| Budget overlay | 0 | `get_status` (free) on entering step 4 and whenever `budget_warning` appears; typical run 15-20 calls | | T1, T2 (R0) |
| After a compaction | 1 | "the summary is your own notes": `cat /tmp/notes.md; git diff`, re-read before any edit | | M4 (R4a); K6 (R2) |
Not fixable by this process: hidden tests asking for what the issue never says (~8%); tasks too big for the call cap.
Removed from v1: the "8 minutes" hard limit (v8s timed out at 8 min; cap set from the time check).

### Where each trick lives in the bundle
| ID | Trick | Rung | system.md rule | system.md command block | /tmp file (agent-written) | eval_config.yaml | agent.yaml / sub-agent | harness (free) |
|---|---|---|---|---|---|---|---|---|
| A1 | one submit, clean-up, scratch only in /tmp | R0 | x | `git status --short` | | | | |
| A2 | heredoc replace, assert one match | R0 | | edit template | | | | |
| A3 | no `write_file`, no graph tools | R0 | | | | | tools list | |
| A4 | syntax check + `PYTEST_EXIT` | R0 | exit-code rules | verify command | /tmp/out.txt | | | |
| A5 | show the bug first + before/after | R0 | x | repro run + `git stash` diff | /tmp/repro.py | | | |
| T1 | `get_status` | R0 | when to call it | | | | tools list | not counted |
| T2 | warning at the right call | R0 | "on a budget warning: go to step 4/5" | | | `max_tool_calls` | | `budget_warning` |
| T3 | per-command timeout | R0 | | | | `timeout_seconds` | | |
| T4 | `tail` on long output | R0 | x | in every python/pytest command | | | | |
| T5 | `timeout 20` on scripts | R0 | | in the repro command | | | | |
| - | real time cap | R0 | (not told) | | | `max_time_minutes` | | |
| K1-K3, X2 | contract, exact names, minimal change, proposed fix | R2 | step 0 template | | | | | |
| K4, K7 | no submit against a failing check; stop when passing | R2 | step 4 gate | | | | | |
| K5, X1 | exact-string search; read the closest test | R2 | step 1 | batched locate command | | | | |
| K6 | re-read before edit, no paging | R2 | x | | | | | |
| M3 | CASE lines, `repr(e)` | R2 | | repro template | /tmp/repro.py | | | |
| X3 | failure reason on exit 1 | R2 | | 2nd verify command | /tmp/out.txt | | | |
| B1 | playbook lines | R3 | x | | | | | |
| B2 | worked examples E1-E3 | R3 | x (examples section) | | | | | |
| X4 | repo history as examples | R3 | step 1 | `git log` / `git show` | | | | |
| M1 | notes file | R4a | headings + when to append | `cat >> /tmp/notes.md` template | /tmp/notes.md | | | |
| M2 | notes printed back | R4a | | appended to verify and before/after | /tmp/notes.md | | | |
| M4 | recovery after compaction | R4a | x | `cat /tmp/notes.md; git diff` | | | | |
| S1 | contract agent | R4b | main prompt: `{contract}` = "your own notes" | | | | `SequentialAgent` + `sub_agents/contract.yaml` (`output_key`, `{contract?}` guard, no tools) | state templating |

### Harness levers (checked in the installed swegemma 0.2.11 / adk_submission 0.2.13 / google-adk 1.36.1)
| # | Lever | Fact | Use |
|---|---|---|---|
| - | YAML callbacks | **not available**: `agent_runner.py` calls `compile_submission` without a callback registry | no injected messages via callbacks |
| L1 | state templating `{key}` in `instruction` (+ `output_key`) | prompt rebuilt from state each call; compaction keeps the system prompt | pinned memo (contract) - needs a 2nd agent to write it |
| L2 | `SequentialAgent` / `LoopAgent` | allowed; no `exit_loop` tool, so a loop always runs its N iterations | contract agent rung; full pipeline shelved |
| L3 | `include_contents: none` | agent sees its instruction, the last handoff message, its own calls (ADK `_get_current_turn_contents`) | clean phase contexts (shelved with the pipeline) |
| L5 | skill scripts via `run_skill_script` | **each run counts 1 call** (checked on v4a traces); `load_skill` is free | only for what a copy-paste command cannot do |
| L6 | `get_status` | free (not counted); true time/calls at the real cap | add back (removed only because the ladder ran at 30 min) |
| L7 | built-in `budget_warning` | in every tool output once <= 10 calls remain, if the cap >= 20 | choose `max_tool_calls` so it fires at the right call |
| L8 | per-agent sampling incl. `include_thoughts` | thoughts stay in history (measured), ~5% of context growth | not worth a rung |
| L9 | `AgentTool` | a sub-agent called like a tool, fresh context | reviewer idea, shelved |
| L10 | `eval_config.timeout_seconds` | per-command timeout | 30-60 s kills runaway scripts (P9) |
| L11 | `run_command` output | stdout and stderr each cut to the **first** 5,000 chars (`result.stdout[:max_chars]`); tracebacks and pytest summaries end at the bottom | always `2>&1 \| tail -n 40` on python/pytest; repro catches exceptions and prints `repr(e)` per case |
Error visibility measured (249 traces, 2,961 `run_command` outputs): the agent sees stdout + stderr of every command;
42 outputs (1.4%) hit the cut (36 stdout, mostly grep; 6 stderr); 7 pytest summaries and ~11 tracebacks lost their end.
Small, but free to fix with `tail` (L11).

### Rungs (structure is the exception: v4 skills and v6 multi-agent cost time with no measured gain; public 0.18-0.22
### bundles are all single-agent)
Agreed 2026-11-25: plumbing folded into the reference (R0); reasoning changes get their own rungs; R4a/R4b are
siblings on R3. R0 -> R3 cumulative (a rung is kept if it passes its bar). Local work checks mechanics only
(bundle validation, prompt commands tested on a synthetic repo as in `tests/bundles/test_prompt_commands.py`, E4B
wiring smoke); solves only on Kaggle 31B.

| Rung | Built on | Tricks | Measured by |
|---|---|---|---|
| R0 reference | v8 | stack: **A1** one submit + clean-up + scratch only in /tmp (v8r2b); **A2** heredoc edit with assert-one-match (v8r2); **A3** no `write_file` / graph tools (v8r1); **A4** syntax check + `PYTEST_EXIT` verify (v2 -> v8v); **A5** show the bug first + before/after diff (v8r5). Plumbing: **T1** `get_status` back; **T2** call cap chosen so `budget_warning` fires at the right call; **T3** `timeout_seconds` 30-60; **T4** `2>&1 \| tail -n 40` on python/pytest; **T5** `timeout 20` on every /tmp script; real time cap | solves, s/task, timed-out commands, cut outputs |
| R2 process | R0 | **K1** contract as text (cases incl. empty/boundary, expected outputs, out of scope); **K2** exact names; **K3** minimal change, narrow don't delete; **K4** no submit against a failing check; **K5** exact-string search first; **K6** re-read <= 40 lines before each edit, never page through a file; **K7** stop once the checks pass; **X1** read the module's closest existing test file and call the code the same way in the repro; **X2** start from the fix the issue proposes, then check every CASE; **M3** self-describing repro (`CASE x: expected .., got .. -> PASS/FAIL`, `repr(e)`, never bare `str(e)`); **X3** on `PYTEST_EXIT=1` show the first failure with `-x --tb=short`, tail 30 | judge: misread, fix_incomplete, wrong_detail, broke_existing; empty error lines; pytest outputs with assertion detail; solves |
| R3 examples | R2 | **B1** playbook lines (one per failure mode; sibling paths tied to the contract's cases); **B2** worked examples E1-E3 (synthetic, <= 400 tokens each); **X4** repo history as examples: `git log --oneline -n 10 -- <file>`, `git show` one related commit | same judge labels; git-history use; solves |
| R4a memory | R3 | **M1** `/tmp/notes.md` (CONTRACT / LOCATION / TRIED / STATUS / BEFORE SUBMIT); **M2** verify and before/after commands print it back; **M4** recovery rule after a compaction summary | content errors after compaction, lost re-reads, re-walked chains; solves |
| R4b contract agent | R3 | **S1** `SequentialAgent`: contract agent (no tools, one reply, `output_key: contract`) -> R3 with `{contract}` pinned | same as R4a + time cost |
| shelved | | full phase pipeline (locate -> fix/verify loop -> submit), reviewer `AgentTool`, footer skill scripts, `include_thoughts: false` (until measured) | only if R4b shows the state memo helps |
Cost: 5 bundles x 30 tasks = 150 task runs.

### Memory file (P1+mem): `/tmp/notes.md`, fixed headings by pillar
```
## CONTRACT        (fixes)   CASE lines incl. empty/boundary; NAMES; OUT OF SCOPE
## LOCATION        (context) file:line, function; siblings the issue's cases reach
## TRIED           (fixes)   edit N: what -> which CASE still FAIL, why
## STATUS          (budget)  step, calls used, time used (from get_status)
## BEFORE SUBMIT   (fixes)   5-line checklist: every CASE PASS; PYTEST_EXIT=0 or pre-existing (git stash);
                             git grep the changed name for other callers; exact names; no check deleted
```
- M1: append inside commands already being run (`cat >> /tmp/notes.md << 'EOF' ... EOF && ...`), short lines.
- M2: the verify and before/after commands end with `cat /tmp/notes.md; git diff --stat`, so the memory is always in
  the last 5 events that compaction keeps and the checklist shows at the submit decision.
- M3 (in P1): repro prints `CASE <name>: expected X, got Y -> PASS/FAIL`, exceptions as `repr(e)`.
- M4: "a summary of earlier work is your own notes; first run `cat /tmp/notes.md; git diff`, re-read before editing".
- Measures: content errors after compaction, lost re-reads, edits right after compaction, re-walked chains
  (`analyze_run.py --compaction`); judge labels.

### Playbook lines and worked examples (P1)
| Failure (judge, 108 failed runs) | Playbook line |
|---|---|
| fix_incomplete 31 | after the fix works, `git grep` the pattern: fix every path the issue's cases reach (sync/async, subclasses, entry points) |
| misread_spec 21 | contract checked through the public interface (K1) |
| wrong_detail 9, invented API | exact names and messages from the issue (K2) |
| broke_existing 7 | narrow checks, never delete (K3) + `PYTEST_EXIT` |
| edge values | empty / None / boundary always a CASE |
| submitted against a failing check | checklist line 1 (K4) |
Worked examples: synthetic repos only (never public tasks), 300-400 tokens each, max 3:
- E1: case list incl. empty, self-describing repro, one minimal edit (draft written in the 2026-11-25 discussion: `parse_size`).
- E2: issue names a new parameter/class -> use exactly that name and place; find the sibling (sync/async) path.
- E3: guard too strict -> narrow, not delete; PYTEST_EXIT shows an existing test failing -> fix once.
Reference asked for by the user: the Konwinski Prize 1st place (Agentless 1.5 + Qwen2.5-Coder 32B, 7.5%) - its
writeup page renders only with JavaScript, so its examples are unread; align E1-E3 to it if the text is pasted.
Risks: the sibling line pulls against K3 (tie it to the contract's cases); every line competes for attention; ~1k
prompt tokens move compaction slightly earlier.

### Trace scan along the user's three fix pillars (2026-11-25; 218 graded dev task runs, OOD-45 excluded)
Scripts: scratchpad `pillars.py`, `peek.py`, `empty.py` (crude regexes; rates are indicative, solved/unsolved splits
are confounded by task difficulty).
| Pillar | Finding | Numbers | Change (rung) |
|---|---|---|---|
| 1 Show the exact bug | the agent almost never reads the **existing tests** of the module before editing; hidden tests are new tests in that file, so its tests show exactly how the code is called and checked (TestClient, Console, ...) | 9/218 runs read a test file before the first edit | step 1: `find tests -name "*<module>*"` + read the closest test (<= 60 lines); the repro calls the code the same way (R2) |
| 1 | repro before the edit is still missing in half the runs | 105/218 (62% solved with, 37% without) | already v8r5; keep |
| 2 Show the error | the model's own repro hides the error: `except Exception as e: print(f"Failed: {e}")` prints an empty message for a bare `AssertionError` | 63 of 514 /tmp script runs (12%), in 31 of 150 task runs | M3 format: `repr(e)` + expected/got per CASE; never print `str(e)` alone (R2) |
| 2 | failing pytest output shows which test failed, not why: v8v prints only `FAILED` lines + last 5 lines | 149 pytest runs: 49 show assertion detail, 23 show FAILED | on `PYTEST_EXIT=1` print the first failure with `-x --tb=short`, tail 30 (R2) |
| 2 | harness keeps the first 5,000 chars (see L11) | 42/2,961 outputs cut | `2>&1 \| tail -n 40` (R0/R1 plumbing) |
| 3 Show fix examples | the repo's **git history is there** (real commits before the baseline, e.g. "Fix support for form values with empty strings"); past fixes to the same file are worked examples in the repo's own style, with their tests | used in 4/218 runs | step 1: `git log --oneline -n 10 -- <file>`, then `git show <sha> --stat` / one diff if a commit looks related (R3, next to the synthetic examples) |
| 3 | issue suggests a fix or code in 95/218 runs (61% solved vs 40%) | | contract: "if the issue proposes a fix, start from it, then check every CASE" (R2) |
Not a pattern: issues with a traceback (11 runs) are all rich_4070 (the too-big task).
History caveat: history ends at the baseline commit (no future fix), so no leakage; check the scorer workspace has the
same history (same snapshots as our bench).

### Open checks before building: answered 2026-11-25 from past traces (scratchpad `q1.py`, `q2.py`)
1. **Skill scripts count.** In all 24 v4a tasks, harness `tool_calls` = trace calls - (`submit_patch`, `get_status`,
   `load_skill`, `load_skill_resource`); each `run_skill_script` counts 1 (e.g. fastapi_14463: 11 + 2 = 13). Loading
   a skill is free; running its script is not. The earlier code reading (L5 "not counted") was wrong. Malformed
   calls are not counted (rich_4070: 74 in the trace, 55 counted).
2. **Thoughts stay in the history, but are small.** Prompt growth not explained by visible output + tool result
   tracks the hidden (thought) tokens of the previous call: 19 -> 38, 76 -> 111, 528 -> 607 (median, by band; ladder
   s1/s2 + probe v7 traces, compaction steps excluded). Most calls think little (median ~19 hidden tokens; 29 of
   ~2,900 calls >= 300), so thoughts are ~5% of context growth. `include_thoughts: false` would save little: stays
   shelved.
3. **A phase agent's text reply does not end the run.** v6 E4B trace: the analyst ended with a text handoff and the
   sequence went on (fixers, then selector, which submitted). Code: the loop breaks on text only after a submit; if
   the whole root agent ends without a submit, the harness nudges and **re-runs the root agent from the start**
   (contract agent included). Also: the selector read the analyst's handoff as user input ("The user is providing
   context ...") - same effect as P6.
   For R4b: the contract agent's instruction includes `{contract?}` and says "if a contract is already written, reply
   OK only", so a nudge costs one short reply; the main prompt calls `{contract}` "your own notes, written before you
   started", not user input.
