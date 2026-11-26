# Session 3: how to ship the three pillars (implementation and test design)

Status: draft for review, 2026-11-25. Builds on `session3_notebook.md` (tricks, target process v2) and
`Failure modes and session 3 plan.md`. Nothing here is built yet.

## 1. The core idea: move decisions out of the model and into tool output

So far every trick was a sentence in the system prompt. A sentence is a request, and 31B follows it only sometimes:
- repro before the edit: 105/218 runs;
- the test file read before the edit: 9/218;
- v4 skills, which were optional: about 1 call in 7.

The harness gives us three places to put behaviour, ordered from most to least reliable:

| Place | Reliability | What it can do |
|---|---|---|
| **Harness config** (`eval_config.yaml`, `agent.yaml` tool list, sampling) | always applied | caps, tools, thinking budget |
| **Our skill scripts** (run in the sandbox, `python3` in `/workspace`, with argv) | deterministic once called | compute things, keep state in `/tmp`, print exactly what the model should see next |
| **Prompt text** (system prompt: re-sent every call, never compacted) | probabilistic | the process, examples, the reasons |

The design: the prompt holds a short process whose steps are **calls to 3 scripts**. The scripts do the bookkeeping
the model is bad at (clock, memory, error capture, before/after, pre-existing failures). Each script ends with one
`NEXT:` line computed from rules. The model still chooses the fix, the cases and the edit. It no longer has to
remember, count or read 5,000 characters of pytest output.

### Verified harness facts behind this (swegemma 0.2.11, google-adk 1.36.1)

- **Execution:** `run_skill_script` runs our `.py` file as `python3 /workspace/.adk_exec_<id>.py <args>` in the task
  sandbox (`adk_eval_core/sandbox/base.py`), so it has git, pytest, `/workspace` and `/tmp`. The temp file is
  deleted afterwards, so it never reaches the patch.
- **Arguments:** a list of strings or key-value pairs (`skill_toolset.py:742`). Short arguments only: 31B breaks long
  string arguments (38% of `edit_file` calls were malformed).
- **Cost:** each script run counts 1 tool call, the same as `run_command`. `load_skill` is free but costs a model
  turn, and it isn't needed to run a script (activation only gates extra tools; check locally, §5 L1).
- **Output:** tool output keeps only the **first** 5,000 chars (`stdout[:5000]`), so scripts print their summary
  first and detail after.
- **Time:** the agent can't see elapsed time without `get_status`, which is free but costs a turn. Scripts can
  measure time themselves with `/tmp/.t0`.
- **Scoring:** tasks run one at a time; 12 h covers everything, including container setup, which isn't counted in
  `max_time_minutes`. The per-task cap is a ceiling, and **the average is what times out** (v8s: about 5.2 min mean
  at an 8 min cap, timed out).

## 2. The three scripts (one skill folder, `skills/fix-loop/`)

| Script | Model calls it as | What it does (deterministic) | What it prints (summary first) |
|---|---|---|---|
| `start.py` | `run_skill_script fix-loop scripts/start.py ["<symbol or module>"]` | writes `/tmp/.t0`; runs `git grep -n` on the symbol (head 15), `find tests -name "*<module>*"`, `git log --oneline -n 8 -- <best file>`; creates `/tmp/notes.md` from the template | `LOCATE` hits, the closest test file, the last commits on that file, `NEXT: read <file>:<line> and <test> (≤60 lines each), then write /tmp/cases.py` |
| `repro.py` | `... scripts/repro.py` | runs `/tmp/cases.py` through a `case(label, fn, expected)` helper the script supplies; catches exceptions as `repr(e)` plus the last frame; if the workspace has an edit, also runs on the baseline (`git stash`, the tested v8r5 logic) | `CASE a: expected 0, got ValueError('') -> FAIL` per case; `BEFORE/AFTER` columns once edited; one line appended to notes; `NEXT:` |
| `verify.py` | `... scripts/verify.py ["tests/test_x.py"]` | syntax check of changed files (`git diff --name-only`); repro; `timeout 150 pytest <file> -q`; on failure, `-x --tb=short` on the first failing test **and the same test on the baseline** (stash) to label it NEW or PRE-EXISTING; repair counter in `/tmp` | `VERIFY #2 3m40s: SYNTAX ok, CASES 3/3 PASS, PYTEST_EXIT=1 (1 NEW: test_x::test_y)`, then the short traceback (tail 30), then `NOTES` (the file), then `NEXT:` |

`NEXT:` rules (in `verify.py`, all thresholds in one constants block at the top of the script):

| State | NEXT |
|---|---|
| every CASE passes, PYTEST_EXIT=0 or only PRE-EXISTING failures | `run git diff, remove scratch files, call submit_patch now` |
| a NEW failure, repair round 1 | `fix the NEW failure shown above (narrow the change, do not delete checks)` |
| repair round ≥ 2, **or** elapsed > soft limit | `stop repairing: keep the version with the most CASE PASS, submit` |
| no CASE ever failed before the edit (no bug shown) and elapsed > checkpoint | `low promise: make the minimal edit the issue proposes, verify once, submit` |

This is "leave early if there's no promise, give time to promising tasks", computed rather than asked for. Promise =
a case that fails before the edit and passes after it.

## 3. How each pillar ships

| Pillar | Trick | Ships as | Model's job |
|---|---|---|---|
| **Budget** | ceiling vs average | `eval_config`: ceiling (e.g. 10 min, 40 calls); the average is controlled by the NEXT rules | none |
| | clock always visible | every script prints `ELAPSED` and `SCRIPT CALLS` (counted in `/tmp`) | none |
| | fast exit after a pass | `NEXT: submit_patch now` (v8r2b clean submit stays in the prompt) | obey |
| | stop repair loops | repair counter → `stop repairing` | obey |
| | low-promise exit | no failing CASE by the checkpoint → minimal edit and submit | obey |
| | backstop | harness `budget_warning` (≤ 10 calls left) | none |
| **Context** | the issue always present | `{problem_description}` in the instruction (v8) | none |
| | the process always present | system prompt (never compacted) | none |
| | task memory | `/tmp/notes.md`: the model writes CONTRACT once; scripts append LOCATION, each CASE result and each VERIFY result; `verify.py` prints it every time | write the contract once |
| | compaction recovery | automatic: the next script call prints the notes | none |
| | no lost endings | summary first, detail capped (traceback tail 30, grep head 15) | none |
| **Fix: 1) the bug** | contract with cases | prompt: CONTRACT lines (names, cases with expected results incl. empty/None/boundary, out of scope, proposed fix) | write it |
| | the bug shown | `repro.py` prints CASE FAIL before the edit | write `/tmp/cases.py` (short: one `case(...)` per line) |
| **Fix: 2) the errors** | no empty errors | the `case()` helper prints `repr(e)` plus the frame; the model never writes `try/except` | none |
| | the real pytest failure | `verify.py` prints the first failing test's short traceback, not only FAILED lines | none |
| | not our fault | NEW vs PRE-EXISTING label via a baseline rerun | none |
| **Fix: 3) examples** | how this repo fixes things | `start.py` prints `git log` for the file; the prompt says `git show <sha>` when a commit looks like the same kind of fix | decide |
| | the closest test as the style guide | `start.py` names it; NEXT tells the model to read it | read it |
| | worked examples | E1–E3 in the system prompt (synthetic; about 600 tokens) | imitate |
| | playbook at the moment of failure | `verify.py` adds one playbook line matched to the failure (e.g. `NameError` → "re-add the import you removed"; a deleted check → "narrow, don't delete") | read |

## 4. The rungs (one change each, all 31B on Kaggle, compared with the LLM judge)

| Rung | Change vs parent | Decides |
|---|---|---|
| **R0** | the stacked prompt v8r2b + v8v + v8r5 + plumbing; real ceiling | the baseline |
| **R1c commands** | the new error and memory logic as copy-paste `run_command` blocks (sibling of R1) | does the logic help when delivered the old way? |
| **R1 scripts** | the same process, but steps 1, 2 and 4 call `start/repro/verify` (no NEXT rules, no clock) | do scripts get called and improve error visibility, without costing solves? |
| **R2 controller** | R1 + clock + NEXT rules + raised ceiling | does average time go down while promising tasks keep their time? |
| **R3 contract + examples** | R2 + CONTRACT lines + E1–E3 + playbook lines | do fixes get more correct (judge: over-broad, wrong name, incomplete)? |
| R4b (optional) | R3 + contract sub-agent (`SequentialAgent`, `output_key: contract`) | only if R3's contracts are often missing |

R1 is the risky rung: it tests whether 31B calls the scripts when they are the written steps, not optional extras as
in v4. If R1 fails on following, R2/R3 fall back to the same logic as copy-paste `run_command` blocks (the v8v
pattern; harder to copy, but proven to work).

## 5. How we test (four levels, cheapest first)

| Level | Where | What it proves | Pass bar |
|---|---|---|---|
| **L0 unit** | `tests/bundles/test_fix_loop_scripts.py`, synthetic git repo (as `test_prompt_commands.py`) | each script's output and state: CASE lines incl. an exception with an empty message; before/after; NEW vs PRE-EXISTING; every NEXT rule (fake clock via env var); notes appended; output summary-first and < 5,000 chars; workspace and stash left clean | all green in `check.sh` |
| **L1 local harness** | `run_local.py` with Ollama (E4B), 2–3 tasks | the mechanics in the real harness: `run_skill_script` without `load_skill`, cwd `/workspace`, argv format, no `.adk_exec` or `/tmp` files in the patch, notes printed after a compaction | no harness errors; clean patches |
| **L2 Kaggle ladder** | ladder notebook, 31B, probe8 + issue_examples14, snapshot watcher | per-pillar behaviour (below) + solved-at-T curve + judge labels | the rung's target measure moves and solves drop by ≤ 1 vs the parent |
| **L3 timing check** | ~20 dev24 tasks at the real ceiling | projected 12 h total: mean agent time × N + setup | projected total ≤ 10.5 h (≥ 12% margin) |

L2 measures (added to `analyze_run.py`; per call, low noise):
- **Following:** share of runs that call each script; step order.
- **Budget:** mean and p90 agent seconds; seconds spent after the first passing verify; repair rounds; low-promise
  exits and how many of them would have been solved (from the snapshots).
- **Context:** empty-error outputs; outputs cut at 5,000 chars; calls after a compaction before the next edit.
- **Fix:** CASE FAIL before the edit; the closest test read before the edit; `git show` used; judge labels
  (over-broad, wrong name, incomplete, gave up).

## 6. Risks and open checks

- **Scorer history:** `git log` exists in the dev workspace; check that the scorer's snapshot has the same history
  before relying on X4 (otherwise `start.py` just prints nothing for it, which is harmless).
- **Prompt length:** measure tokens per rung (R3 target ≤ 3.5k system tokens).
- **Over-control:** NEXT rules that are wrong make it worse; the snapshots let us replay "what if we had stopped at
  T" offline before trusting a threshold.
- **Leakage:** none expected (scripts read only the workspace); the thresholds are tuned on dev only, never OOD-45.
- **The setup time per task** on the scorer is unknown; L3 estimates it from the v8s timeout and the scored runs.

## 7. Session 3 bundles, exactly (agreed 2026-11-25: 5 bundles × probe8 = 40 task runs, about 5.5 h wall)

### 7.1 What all five share (none of this changes between bundles)

| Item | Value |
|---|---|
| Agents | **one `LlmAgent`** in every bundle. No sub-agents, no `SequentialAgent`/`LoopAgent`, no `AgentTool`, no LoRA |
| Model / sampling | 31B; temperature 0.2, top_p 0.95, max_output_tokens 8192, thinking_budget 4096, include_thoughts true |
| Tools | `run_command`, `read_file`, `edit_file`, `submit_patch` (v8r2b's set: no `write_file`, no graph tools, no `get_status`, because `get_status` would show the 30 min ladder ceiling) |
| eval_config | max_tool_calls 40 (so the harness `budget_warning` fires from call 30), max_time_minutes 30 (the ladder ceiling; the snapshots give solved-at-T), timeout_seconds 240, max_turns 80 |
| Instruction | `{problem_description}` and `{hints?}` pinned at the end (v8) |
| Edits | heredoc Python replace that asserts exactly one match (v8r2) |
| Hygiene and submit | scratch files only in /tmp; `git status --short` before submitting; submit once, then reply "Done" (v8r2b) |
| Time | no bundle tells the model a time limit in the prompt; only R2's scripts print elapsed time |
| Long code | always written with `run_command` heredocs into /tmp files; **script arguments are only short paths or names** (v7 lesson: long code in `run_skill_script` args lost `file_path`/`skill_name` in 5 of 14 tasks) |

### 7.2 The matrix

| | R0 | R1c | R1 | R2 | R3 |
|---|---|---|---|---|---|
| **Kind** | pure prompting | prompting + tricks as copy-paste commands | prompting + tricks as **skill scripts** | R1 + budget controller | R2 + fix guidance |
| **Parent** | v8r2b + v8v + v8r5 | R0 | R0 (sibling of R1c) | R1 | R2 |
| **Skills** | none | none | `skills/fix-loop/` (start, repro, verify) | same, clock + NEXT on | same, playbook lines on |
| **How the bug is shown** | v8r5: copy the issue's code to /tmp/repro.py and run it | model writes /tmp/cases.py from a template with a `case()` helper (CASE lines, `repr(e)`) | same cases.py, the helper supplied by `repro.py` | same | + CONTRACT (cases with expected results) before the cases |
| **How errors are shown** | v8v verify: PYTEST_EXIT, FAILED lines, tail 5 | verify command: PYTEST_EXIT, then `-x --tb=short` tail 30 of the first failure | `verify.py`: same + NEW vs PRE-EXISTING label (baseline rerun) | same | + one playbook line matched to the failure |
| **Memory** | none | verify command appends a result line to /tmp/notes.md and prints the file | scripts append LOCATION / CASE / VERIFY lines and print the notes | same | + the model writes CONTRACT into the notes once |
| **Budget** | prompt rules (edit by call 12, nothing new after 20) + `budget_warning` | same | same | + ELAPSED on every script output + `NEXT:` rules (§2) | same |
| **Examples** | none | none | `start.py` prints `git log` for the file + the closest test path | same | + E1–E3 in the prompt; rules "read the closest test", "start from the issue's proposed fix", "git show a similar commit" |
| **What the model must remember** | everything | the commands | 3 script names | 3 script names + "obey NEXT" | + the contract |

What each comparison answers:
- **R1c vs R0:** does the new error and memory logic help, delivered the old way?
- **R1 vs R1c:** same logic. Are scripts followed better than long commands?
- **R2 vs R1:** does the budget controller cut time without losing solves?
- **R3 vs R2:** do the contract and examples improve fix quality (judge labels)?

**R2 and R3 are built on R1, not R1c:** clock and NEXT rules in shell would be long commands that 31B copies badly.
The risk is that if R1's scripts are not called, R2/R3 learn little. So R2/R3 are analysed on the tasks where the
scripts were called, and R1c is the fallback vehicle for session 4.

### 7.3 Each bundle as the model sees it

**R0: pure prompting (the stacked baseline).** Files: `agent.yaml`, `eval_config.yaml`, `configs/sampling.yaml`,
`prompts/system.md`. The prompt is v8r2b's with two blocks merged in:
1. Locate (v8 text: grep the most specific identifier, read only target lines).
2. Show the bug (v8r5: copy the issue's code into /tmp/repro.py, `timeout 20`, at most 2 calls).
3. Edit (v8r2 heredoc replace).
4. Before/after diff command (v8r5) + the verify command with PYTEST_EXIT (v8v).
5. Hygiene, submit once, "Done" (v8r2b).

No new wording beyond the merge.

**R1c: the new logic as copy-paste commands.** Same files as R0. The prompt changes in steps 2 and 4 only:
- Step 2 gives a cases template: one heredoc writes /tmp/cases.py, starting with a 6-line `case(label, fn, expected)`
  helper (prints `CASE label: expected .., got .. -> PASS/FAIL`, `repr(e)` on exceptions), then one `case(...)` line per
  case, then `cd /workspace && timeout 20 python /tmp/cases.py 2>&1 | tail -n 40`.
- Step 4's verify command is extended: after PYTEST_EXIT, rerun the first failure with `-x --tb=short | tail -n 30`,
  append `VERIFY: exit, cases` to /tmp/notes.md, `cat /tmp/notes.md`.

Every command is pinned by a unit test (the `test_prompt_commands.py` pattern).

**R1: the same logic as skill scripts.** Adds `skills/fix-loop/SKILL.md` + `scripts/start.py`, `repro.py`,
`verify.py`; `agent.yaml` gets `skills: [skills/fix-loop]`. The prompt's steps become:
- Step 1: `run_skill_script("fix-loop", "scripts/start.py", ["<symbol>"])`. It prints grep hits, the closest test
  file and `git log -n 8` for the top file, and creates /tmp/notes.md.
- Step 2: one heredoc writes /tmp/cases.py, with only `case(...)` lines (the helper comes from the script). Then
  `run_skill_script("fix-loop", "scripts/repro.py")`.
- Step 3: edit as before.
- Step 4: `run_skill_script("fix-loop", "scripts/verify.py", ["tests/test_x.py"])`. It runs the syntax check, the
  cases before/after, pytest and the NEW/PRE-EXISTING rerun, then prints the notes.
- Step 5: as R0.

If a script errors, the prompt says to run the R0 command instead (fallback written in).

**R2: R1 + the budget controller.** Same files as R1. In the three scripts a constants block switches on:
- `CLOCK=True`: /tmp/.t0 is written by `start.py` (or by the first script run), and every output starts with
  `ELAPSED 3m10s | SCRIPT CALLS 4`.
- `NEXT_RULES=True`: the §2 table.
- Starting thresholds, from the traces: checkpoint 4 min (v8r5's solves all landed by minute 4); soft limit 7 min;
  2 repair rounds. They are tuned later offline on the snapshots, never on OOD-45.

One prompt paragraph: "Every script ends with a NEXT line. Do what it says unless the output shows it is wrong."

**R3: R2 + the contract and examples.** Same files as R2.
- The prompt adds:
  - the CONTRACT block, written to /tmp/notes.md in the same heredoc call as /tmp/cases.py: NAMES, CASES with
    expected results incl. empty/None/boundary, OUT OF SCOPE, PROPOSED FIX;
  - three rules: read the closest test file `start.py` named before the edit; start from the issue's proposed fix
    when it has one; `git show <sha>` when a commit in the log looks like the same kind of fix;
  - worked examples E1–E3 (synthetic, about 600 tokens).
- `verify.py` turns on `PLAYBOOK=True`: one line matched to the failure type.

### 7.4 Pass bars (pre-registered, written into each NOTES.md)

| Bundle | Target measure | Bar | Solve guard |
|---|---|---|---|
| R0 | (baseline) | repeat submits ≈ 0; tested after the last edit ≥ 5/8 | ≥ 3/8 |
| R1c | empty-error outputs; tasks with a CASE FAIL before the edit | empty errors ≈ 0; CASE FAIL ≥ R0 + 2 tasks | ≥ R0 − 1 |
| R1 | script follow rate; malformed calls | verify.py called in ≥ 6/8; malformed calls/task ≤ 0.2 | ≥ R0 − 1 |
| R2 | mean agent seconds; seconds after the first passing verify | mean ≤ R1 × 0.8; NEXT obeyed ≥ 70% | ≥ R1 − 1 |
| R3 | judge fix-quality labels (over-broad, wrong name, incomplete) | those labels down by ≥ 2 vs R2; contract written in ≥ 6/8 | ≥ R2 − 1 |

### 7.5 What changed while building (2026-11-25)
- **Task set:** `s3mix8` replaces probe8. It holds 3 sometimes-solved, 3 never-run and 2 never-solved tasks (the T1
  guard). httpx_3672 is excluded because its grades disagree. The ladder ceiling is 15 min, not 30.
- **Where the old candidates went:**

  | Bundle | Candidates |
  |---|---|
  | s3r0 | s3a, C5, C6, C7 (re-read before each edit) |
  | s3r1c / s3r1 | C4 (the summary is your own notes); s3r1 also C10 |
  | s3r2 | C3, C9 (NEXT lines) |
  | s3r3 | C1, C2, C8, C11 |
  | L3 | C12 |

- **One script instead of three:** `fixloop.py` takes the subcommands start / repro / verify, so the flags live in
  one block. A test enforces that the three copies differ only there.
- **The model's /tmp on Kaggle:** the ladder runs in the harness's subprocess sandbox, which rewrites the text
  "/tmp" only inside commands. Paths inside a Python script are not rewritten. So fixloop finds the model's /tmp
  through `TEST_TMPDIR` / `TMPDIR`. The docker scorer sets `TEST_TMPDIR=/tmp`, so both sandboxes see the same files.
  This is covered by a test and checked again by an L1 run in the subprocess sandbox.
- **Judge view:** the judge shows only 800 characters per output, which cuts the NEXT line. So the facts now carry
  fixloop calls, CASE FAIL before the edit, empty errors and every NEXT line with whether it was obeyed.
- **Step measures:** `analyze_run` checks whether a gold file was read before the first edit and whether the first
  edit was in a gold file. This is file-level, not hunk-level: a simpler first version of the planned check.

## 8. Build plan (needs approval, plan mode)

Files: `skills/fix-loop/` (SKILL.md + 3 scripts) in the R1–R3 variants; `prompts/system.md` per rung;
`tests/bundles/test_fix_loop_scripts.py`; the new measures in `analyze_run.py` (+ tests); ladder session 3 via
`build_ladder.py`. Order: L0 tests → scripts → R0–R3 bundles → L1 local run → ask for a Kaggle session.
