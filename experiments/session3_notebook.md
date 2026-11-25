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
