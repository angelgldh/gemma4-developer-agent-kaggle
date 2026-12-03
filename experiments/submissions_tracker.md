# Submissions tracker

One entry per version of `submission/`. Each version is a git tag (`v1`, `v2`, …), so any submission can be restored with `git checkout <tag> -- submission/`.

## Workflow per version

1. Edit `submission/`.
2. Validate and build the zip: `python src/utils/package.py`.
3. `git status` (no `data/`, no zip, no secrets), commit, `git tag vN`.
4. Upload to the private dataset `angelgldh/gemma4-coding-agent-dec2026`: `python src/utils/upload_dataset.py` (dry run), then `--yes`. It refuses uncommitted changes and uses "<tag> <commit>" as the version note.
5. Optional GPU test run on the debug set; record results below.
6. Submit via the CPU submit notebook; record the public score below.

Debug set (8 tasks): `requests_7505 requests_7433 fastapi_13207 fastapi_14186 rich_3905 httpx_3672 fastapi_14297 rich_3675`

Reading scores: the public leaderboard has ~60 tasks and is noisy (identical submissions measured 0.06–0.12). A difference of 1–2 tasks is not a real difference.

## Summary

| Tag | Date | Commit | Model | Change in one line | Debug set | Public LB | Status |
|---|---|---|---|---|---|---|---|
| v1 | 2026-11-10 | afc1d6d | 31B | First baseline: single grep-first agent, thinking on | – | 0.13 | scored (ref 58222178) |
| v2 | 2026-11-12 | a6c690d | 31B | Visible pytest exit code in the verify step | dev12 31B: 6/12 (local re-grade) | 0.15 | scored (ref 58277375) |
| v3 | 2026-11-14 | a5b2b82 | 31B | = variant v3b: tool call every turn, narrow reads, small edits, syntax check before tests | dev24 E4B: 5/24 (same as v2, better behaviour); 31B dev24: 11/24 (local re-grade) | 0.13 | scored (ref 58346249) |
| v4 | 2026-11-16 | 17e223c | 31B | = variant v4a: 60-call cap, five-step routine prompt, 4 step skills + 3 helper scripts, graph tools | 31B dev24 run in progress (debug_run v6); E4B smoke: rich_3905 resolved 2/2 | **timed out** (no score) | error: over 12 h (ref 58437153) |
| v5 | 2026-11-20 | 3fe8678 | 31B | = variant v4c: v4b fitted to time (thinking 2048, 40 calls, 6 min, no graph tools) | 31B dev24 time check NOT run before submitting (user's call); 31B dev24 11/24 (run afterwards) | 0.12 | scored (ref 58619959; ~13 h from submit to score, incl. queue) |
| v6 | 2026-11-21 | (this commit) | 31B | = variant v6: SequentialAgent analyst (repro + locate + P2P baseline) -> 2 parallel fixers (SEARCH/REPLACE) -> selector (candidates.py pick, always submits); 6 min / 40 calls | never run on 31B; E4B spike only (rich_3905 unresolved, 610 s of 720) | **timed out** (no score) | error: over 12 h (ref 58688352; user's call: v6 as is) |
| v11 | 2026-12-01 | 6e40a4d | 31B | v10 + self-distilled LoRA main_lora (rank 16, 23 trajectories) | lora_heldout10 31B: 7/10 vs v10 4/10 | 0.13 (private 0.10) | scored (ref 59202936) |

---

## v1: grep-first single-agent baseline

**Date drafted:** 2026-11-10
**Goal:** get a first valid, scored submission with a sensible config built from our EDA and the community's measurements. This is the reference point every later version is compared against, not an attempt at a top score.

### Configuration

| File | Setting | Value | Why |
|---|---|---|---|
| `agent.yaml` | model | `gemma-4-31b-it-qat-w4a16-ct` | Best-measured model; small-model bonus later |
| | adapter | none | Sample adapters are no-ops (all `lora_B` zero) |
| | agents | single `LlmAgent`, no sub-agents | Analyzer sub-agent showed no gain in a community 129-task study (51 vs 50) |
| | tools | `run_command`, `read_file`, `edit_file`, `write_file`, `get_status`, `submit_patch` | Graph tools dropped: weak signal, no async code, and `search_similar_code` can overflow context and lose the patch |
| `configs/sampling.yaml` | thinking | `thinking_budget: 4096`, `include_thoughts: true` | Biggest measured effect: ~23 vs ~50 of 129 solved (thinking off vs on) |
| | `max_output_tokens` | 8192 | prompt + max output over 32,768 is rejected by vLLM and kills the task |
| | sampling | temperature 1.0, top_p 0.95, top_k 64 | Gemma defaults; tied for best in the community study |
| `eval_config.yaml` | `max_time_minutes` | 7 | 5–9 min measured flat; 7–8 min runs finished within 12 h |
| | `max_tool_calls` | 28 | Runs still exploring after many calls rarely succeed |
| | `max_turns` | 80 | Safety cap; calls/time should bind first |
| | `timeout_seconds` | 240 | Also the scoring pytest timeout; too low fails correct patches |
| `prompts/system.md` | ~800 tokens | see below | |

### System prompt, in short

- **Reading the task:** treat it as a spec of a change that already exists (tasks are merged PRs); ignore template noise and links; use names exactly (hidden tests reuse them); apply given code snippets; for title-only tasks make the smallest natural change.
- **Workflow with call pacing:** locate (calls 1–6) with `git grep` / `git log -S` / ranged `read_file` → edit by call 12 → verify by running the related existing test file with output to `/tmp` and `tail` → `submit_patch` by call 20.
- **Rules:** never touch tests or runner config; scratch files only in `/tmp` via `run_command`; no full test suite, no pip; change approach after two identical failures; `get_status` is free; always submit a source edit.
- **Task repeated at the end** via `{problem_description}` so it survives context compaction. (No other `{…}` allowed in the prompt: ADK treats them as state variables.)

### Hypotheses this version tests

1. A plain grep-first agent with thinking on scores in the range of the best public notebooks (~0.18–0.24 public LB).
2. Reading guidance (spec framing, literal names) helps on PR-style statements.
3. Call pacing keeps most tasks well under 7 minutes, so the full run fits in 12 hours.

### What to look at in the GPU test run

- Does every task end with `submit_patch` and a non-empty patch?
- Tool calls and minutes used per task: are many tasks hitting the 28-call or 7-minute cap? If many hit 7 minutes, lower to 6 (12 h risk).
- Does the agent follow the `> /tmp/out.txt; tail` pattern, or does it lose pytest output?
- Does the `find … | grep` test-file search work in the sandbox?
- Does `include_thoughts: true` fill the context quickly (look for compaction events in traces)?
- Which failures are agent mistakes vs unguessable tasks?

### Known risks

- 7 min × ~120 tasks = 14 h if every task used its full time; relies on most tasks ending early.
- Call-pacing numbers (6 / 12 / 20) come from a public recipe, not measured with this exact prompt.

### Results

| Run | Date | Tasks | Resolved | Avg min/task | Avg calls/task | Notes |
|---|---|---|---|---|---|---|
| GPU test (debug set) | 2026-11-11 | 8 | 1 (rich_3905) | 4.4 | 18 | Notebook `gemma4-agent-debug-run` v1, 43 min wall (vLLM start 8 min). Outputs in `data/runs/v1_debug/`, analysis via `python src/utils/analyze_run.py data/runs/v1_debug`. **Phase 2 in this notebook looks unreliable**: requests_7433 patch is equivalent to the reference but failed (hidden tests need the `httpbin` fixture; `pytest-httpbin` is not in the wheels); 4 tasks ended with pytest exit 2 (could not run) and the notebook did not save test output. |
| GPU test re-graded locally | 2026-11-12 | 8 (7 calibrated) | **5/7** (fastapi_13207, fastapi_14297, requests_7433, requests_7505, rich_3905) | – | – | Same v1-31B patches, graded with `src/local_eval/grade_patches.py` in the calibrated Docker sandbox. Kaggle's notebook said 1/8: its grading under-counted 4 genuine fixes. Fails: httpx_3672 (exit 2), rich_3675 (1 hidden test). fastapi_14186 not calibrated. |
| Public LB | 2026-11-11 02:31 UTC | ~60 | 0.13 (~8 tasks) | – | – | Completed without errors within 12 h. LB context on 2026-11-11: 5,444 teams, median 0.15, 90th pct 0.18, top cluster 0.24, #1 0.29. Submission ref 58222178; dataset version `v1 afc1d6d`; submit notebook `angelgldh/gemma4-agent-submit` v1. Submitted before the GPU debug run to get a baseline early. |
| Local Docker, E4B (`v1_e4b_dev12_r1`) | 2026-11-12 | 12 (dev12) | 1 (fastapi_14463) | 7.5 | 12.4 | First trustworthy local run (calibrated tasks, Docker sandbox, Ollama E4B, 12-min cap instead of 7). Outputs in `data/local_eval/runs/v1_e4b_dev12_r1/`. No leaks. 0 test-file edits survive grading, but rich_3454 spent 5 edits on tests. |

### Learnings / next steps

- Valid end to end: zip accepted, agent ran on the hidden set, finished inside 12 h with 7 min / 28 calls.
- 0.13 is roughly 8 of ~60 public tasks; the LB median (0.15) is ~1 task higher, within noise. Top public cluster (0.24) is ~6 tasks higher.
- No per-task information from the LB. GPU debug run done (see Results).
- Debug run, per task: rich_3905 solved. requests_7433 and fastapi_14297: right file, sensible fix, failed in Phase 2 for likely environment reasons (needs confirming). fastapi_14186 (10 files) hit the 7-min cap; httpx_3672 (7 files) ran out of calls and said so; rich_3675 missed a second file (`rich/diagnose.py`); requests_7505 used all 28 calls; fastapi_13207 changed the right file with a different approach.
- Agent behaviour: it verifies with its own `/tmp` scripts and almost never runs the existing test files (pytest run in 1 of 8 tasks), despite the prompt asking it to.
- Before tuning the prompt: make local evaluation trustworthy. Run Phase 2 with the REFERENCE patches (no model, CPU) to see which tasks can pass at all in this environment, and save test output for every task.
- Local baseline (E4B, dev12, 1/12): the agent now runs the existing test file in 10 of 12 tasks, but **the prompt's test command hides failures**: `pytest ... > /tmp/out.txt 2>&1; tail -n 30 /tmp/out.txt` reports tail's exit code (always 0), and `-x` stops at the first failure. In rich_3061/3296/3454/3675 the agent saw exit 0 and submitted patches that broke 12-63 existing tests. Fix for v2: make the exit code visible (`...; echo "PYTEST_EXIT=$?"` before tail) and tell the agent not to submit while existing tests fail unless the task changes that behaviour.
- Other local failure modes: wrong file (fastapi_14266, fastapi_14487 edited docs instead of `docs_src/`), missed second file (rich_3675, requests_7505), multi-file tasks too big for the budget (httpx_3672, fastapi_15800), near misses (requests_6592 and requests_7505: 1-2 hidden tests fail).

## v2: visible test exit code (prompt fix)

- Base: v1 (`git tag v1`). Single change, in `prompts/system.md` step 3 (Verify), plus agent name `swe_agent_v2`:
  - test command is now `python -m pytest tests/test_x.py -q > /tmp/out.txt 2>&1; echo "PYTEST_EXIT=$?"; tail -n 40 /tmp/out.txt` (no `-x`), with a note that only `PYTEST_EXIT=0` means passed;
  - "ignore pre-existing failures" replaced by: read the FAILED lines, do not submit while existing tests fail because of your change unless the task changes that behaviour; if unsure, compare with `git stash`.
- Hypothesis: v1 agents submitted patches that broke existing tests because `; tail` always reported exit 0 (4 rich tasks in `v1_e4b_dev12_r1`). Seeing the real result should turn some of those into fixes.
- Local A/B: `v2_e4b_dev12_r1` vs `v1_e4b_dev12_r1` (dev12, E4B, 12-min cap). Noise not measured yet, so +/-1-2 tasks is inconclusive.

### Results

| Run | Date | Tasks | Resolved | Avg min/task | Avg calls/task | Notes |
|---|---|---|---|---|---|---|
| Local Docker, E4B (`v2_e4b_dev12_r1`) | 2026-11-12 | 12 (dev12) | 2 (fastapi_14463, requests_6592) | 8.3 | 10.2 | vs v1: +1 win (requests_6592), 0 losses. 5 tasks hit the 12-min cap (v1: 0). No leaks. |
| Public LB | 2026-11-12 15:29 UTC | ~60 | **0.15** (v1: 0.13) | – | – | Submission ref 58277375; dataset version `v2 a6c690d`; submit notebook `angelgldh/gemma4-agent-submit` v2 (zip checked identical to the v2 commit). |
| Kaggle 31B debug (`v2_31b_dev12`), re-graded locally | 2026-11-12 | 12 (dev12) | **6/12** (fastapi_14463, httpx_3672, requests_6592, requests_7505, rich_3296, rich_3454) | 4.0 | 22.1 | Kaggle notebook said 2/12. vs v2-E4B 2/12. No time-cap hits (all < 6 min), but 5/12 used all 28 calls and 2 submitted empty patches (fastapi_14266, rich_3061); first edit often late (calls 15-29). |
| Kaggle 31B, OOD-45 held-out (`v2_31b_ood45`, notebook v4) | 2026-11-13 | 31 (calibrated, no urllib3_5279) | **28/31** (Kaggle grade and local Docker re-grade agree on all 31) | 4.2 | 17.0 | Fails: feast_6860 (7-min cap), tox_4094, tox_4097 (empty patch, 28 calls). 4 tasks hit the call cap. Leak audit clean (checked by hand on tool-call args too). Cuts: without env_overlay 18/20, without interface_hint/spec_added 24/27, macro per repo 0.923. |
| Local Docker, E4B, OOD-45 (`v2_e4b_ood45_r1`) | 2026-11-13 | 32 (calibrated) | 13/32 (12/31 on the Kaggle set) | 7.3 | 9.2 | 6 timeouts (12 min); great_tables_872/873 lost to a local pytest segfault whose core dump went into the patch (see backlog). |

### Learnings (v2 local run)

- Where the agent reached the test step, its patches no longer broke existing tests: rich_3296 graded 1 failed / 23 passed (v1: 20 failed), rich_3675 1 failed / 98 passed (v1: 63 failed). The remaining failure in each is the new hidden test.
- The agent never actually saw `PYTEST_EXIT` != 0 and never used `git stash`, so the "fix before submitting" rule is untested so far.
- 1/12 -> 2/12 is within noise. Noise (v1 vs v1) still unmeasured.
- 5 timeouts, not caused by the prompt change (none of them reached the test step). Typical model speed was unchanged (median 16-17 s per step in both runs). Time went into a few very long turns (up to ~6,000 output tokens, ~5 min) and text-only turns with no tool call ("The user wants me to continue..."). In rich_3061 the agent read `rich/text.py` in chunks repeatedly: after events compaction (~14k tokens) it lost what it had read and started again.
- Candidate next changes (one at a time): forbid text-only turns / require a tool call every turn; read with `git grep -n` + narrow ranges instead of whole-file chunks; cap long thinking (check whether Ollama honours `thinking_budget`).

### Learnings (v2 31B debug run, dev12)

- 31B is about 3x E4B on the same tasks (6/12 vs 2/12). Some E4B failure modes are E4B-only: no time-cap hits with 31B.
- 31B's main failure mode is over-exploration: 5/12 tasks hit the 28-call cap, first edit late, 2 empty patches.
  Phase 3 v3b (narrow reads, small edits, tool call every turn) should target "calls before first edit" and
  "hit call cap", not only timeouts.

### Learnings (v2 on OOD-45, 31B and E4B)

- Kaggle's grading can be trusted for OOD-45: with the dataset's add-on (which installs task dependencies) it agrees
  with the local Docker re-grade on 31/31 tasks. On public tasks the plain notebook said 2/12 vs 6/12 locally, so the
  missing dependency install is almost certainly that gap. Fixing it for public tasks is a backlog item.
- 31B vs E4B on the same 31 held-out tasks: 28 vs 12. The 31B/E4B gap (~2.3x) matches dev12 (6 vs 2).
- OOD-45 (calibrated, rewritten g1 statements) is near the 31B ceiling: 90% here vs 50% on dev12 and 0.15 on the
  leaderboard. The g1 statements are detailed issue reports; public and probably hidden statements are PR titles and
  bodies, often bare titles. Use OOD-45 at 31B as a regression check, not to rank variants.
- The leaderboard gap is not the 12-hour budget (an overrun is a submission error, and 31 tasks took 2.3 h, ~9 h per
  120 tasks). Task difficulty and statement style are the main suspects.

## v3a: mirror the closest existing feature + required /tmp behaviour check (experiment, not kept)

- Variant `experiments/variants/v3a` (see its NOTES.md), parent v2. Tag `exp/v3a`.
- Local A/B on dev24 (E4B, 12-min cap): `v3a_e4b_dev24_r1` vs v2 dev24 = `v2_e4b_dev12_r1` + `v2_e4b_dev24new_r1`
  (the 12 new tasks were run on 2026-11-12 with the unchanged v2 bundle; same settings, so merging is valid).

| Metric (24 tasks) | v2 | v3a |
|---|---|---|
| Resolved | 5 (fastapi_14463, requests_6592, requests_7309, fastapi_14786, rich_3905) | 5 (same tasks) |
| Files ok (changed exactly the reference files) | 10 | 10 |
| Tasks with a /tmp behaviour check (target of B) | 0 | 2 |
| Empty patches | 4 | 1 |
| Timeouts (12 min) | 5 | 5 |
| Text-only turns (model replies without a tool call; corrected 2026-11-13, was 37 / 28) | 14 | 6 |
| Mean tool calls / duration | 9.6 / 395 s | 12.8 / 474 s |

- Verdict: neutral, not kept. B was followed in only 2/24 tasks even when phrased as required; A did not change which
  files were edited. Fewer empty patches (4 -> 1) is the only gain and is within noise. It costs ~3 calls and ~80 s
  per task, which matters for 31B (call cap). v3b builds on v2.
- Learning: E4B ignores "required" steps placed mid-list in a long prompt. If a behaviour check is worth having, it
  needs a structural slot (a sub-agent or skill step), not one more bullet.
- Ops: the OOD-45 calibration started after this run was lost: the charger came off at ~23:07, the Mac idle-slept on
  battery at 01:47 despite `caffeinate -i`, and the first OOD-45 task took 4.3 h of mostly sleep. Re-run on AC power.

## v3b: tool call every turn + narrow reads + small edits + syntax check (kept; promoted to submission/ as v3)

- Variant `experiments/variants/v3b`, parent v2. Run `v3b_e4b_dev24_r1` (2026-11-13): 5/24 resolved, the same 5 as v2,
  but only the first 10 tasks ran at normal speed. From ~11:00 the Mac throttled (lid closed, see harness Risks):
  model calls 85-126 s instead of ~25 s, and 13 of the last 14 tasks hit the 12-min cap after 1-12 calls.
  requests_6592 was paused mid-task (charger off). These 15 tasks are re-run as `v3b_e4b_dev24_r1b`.
- OOD-45 calibration `ood45_v1`: 32/45 tasks calibrated (2026-11-13, valid: grading barely uses the model).
  The first v2 OOD-45 run was throttled too and discarded (`v2_e4b_ood45_THROTTLED_discard`).

- Re-run `v3b_e4b_dev24_r1b` (15 tasks, 2026-11-13 evening, AC power, lid open, Ollama latency 19-48 s per call: not
  throttled). Merged result `v3b_e4b_dev24_merged` = the 9 valid tasks of r1 + the 15 re-run ones (built by copying
  rows, patches, task results and traces; see its MERGED.txt).

| Metric (24 tasks) | v2 | v3b |
|---|---|---|
| Resolved | 5 | 5 (the same tasks) |
| Timeouts (12 min) | 5 | 2 |
| Empty patches | 4 | 2 |
| Text-only turns (model replies without a tool call) | 14 | 9 |
| Mean calls before first edit | 4.8 | 4.4 |
| Tasks that ran pytest / saw failing tests | 17 / 3 | 19 / 7 |
| Mean tool calls / duration | 9.6 / 395 s | 11.6 / 398 s |

- Promoted to `submission/` as v3 on 2026-11-14 (user's call: test it on the leaderboard and on 31B dev24 in parallel).
- Verdict: kept as the parent for v3c (decision rule: behaviour metrics; solve rate equal). Every targeted metric moved
  the right way: fewer timeouts and empty patches, fewer text-only replies, more test runs that actually surface a
  failure. Not promoted to `submission/` yet: the gain is in behaviour, not solves, and 31B is untested on v3b.
- Measurement fix: `analyze_run.py` counted every trace event without a tool call as a text-only turn, but the harness
  logs one model reply as up to three events (thinking, text, tool call) sharing `elapsed_s`. v3b's prompt makes the
  model write a short line before each call, so the old count read 110 for v3b (and 37 / 28 for v2 / v3a). The metric
  now counts model replies (test `test_text_turns_count_model_replies_not_events`).
- 31B on Kaggle (`v3b_31b_dev24`, notebook v5, 2026-11-14): **11/24** after local re-grade (Kaggle's notebook said
  5/24; same under-count as before). On the 12 dev12 tasks shared with `v2_31b_dev12`: v3b 5 vs v2 6 (1 loss,
  httpx_3672; 0 wins). Behaviour unchanged at 31B: mean first edit at call 13.6 vs 13.8, call-cap hits 5 vs 5, empty
  patches 2 vs 2. Across all 24 tasks: 9 call-cap hits, 3 timeouts. Leak audit clean.
- Public LB for v3: **0.13** (v2: 0.15). Within the measured noise (identical submissions 0.06-0.12).
- Learning: v3b's prompt changes fix E4B behaviour (timeouts, text-only replies) but do not touch 31B's main failure,
  over-exploration up to the call cap (judge: budget_call_cap is the top secondary label, 7/13 failures). The next
  31B experiment has to target the first edit and the call budget directly.
- Remaining failure mode: the model still sees failing tests (7 tasks) and submits anyway, or reverts and re-applies
  (rich_3296). Next lever is what to do after a red test, not how to get there.

## v4a: staged routine carried by skills (promoted to submission/ as v4, 2026-11-16; reverted 2026-11-20)

- Variant `experiments/variants/v4a` (see its NOTES.md), parent v3b, tag `exp/v4a`. Bundle of four changes: 60-call
  cap; prompt rewritten as a five-step routine; four skills named by step (`step2-locate-code-with-grep-and-graph-tools`,
  `step3-make-minimal-safe-edit`, `step4-verify-change-with-targeted-tests-in-tmp`, `step5-review-patch-and-submit`)
  with helper scripts `outline_file.py`, `find_related_tests.py`, `check_patch.py`; graph tools added.
- Submitted together with the 31B dev24 debug run (user's call, to use the day's submission window) instead of after
  it, so the 12 h projection was not checked first. Risk: a 12 h overrun is a submission error.
- Local E4B smoke, rich_3905, same bundle twice: both resolved (153 s, 171 s). Run 1 loaded the step2 and step3 skills;
  run 2 loaded none and read the whole file twice before grepping. Neither loaded step4/step5, both ran bare `pytest`.
  `load_skill` does not count against the call budget (harness 5 calls vs 8 in the trace). On-demand loading is
  unreliable on E4B; candidate follow-up: call the three scripts directly from the prompt's step lines.

- **31B on Kaggle (`v4a_31b_dev24`, debug_run v6, 2026-11-16): 12/24** after local re-grade (Kaggle notebook: 5/24).
  Paired with `v3b_31b_dev24` (11/24): 1 win (httpx_3672), 0 losses, 11 both. +1 net = noise by our rule.
  - Skills used: 22/24 tasks loaded a skill (step2 22, step3 13, step4 11, step5 8); scripts run 22 times
    (`find_related_tests` 9, `check_patch` 8, `outline_file` 5); graph tools in 1 task.
  - Behaviour vs v3b: empty patches 4 -> 0; cap hits 9 -> 10 (of 60 now); timeouts 3 -> 8; /tmp checks 16 -> 20;
    submitted after failing tests 5 -> 3; first edit call 11.2 -> 12.4 (115 s -> 120 s).
  - Judge: root causes in the budget phase 3 -> 0; fix phase 4 -> 7 (`fix_incomplete` 5). Remaining failures are
    about solution quality, not running out. Top secondary still `budget_call_cap` (7/12).
  - Time: 321 s/task on Kaggle incl. setup (v3b 252 s) -> ~10.7 h per 120 tasks (limit 12 h). v4 on the LB uses this.

- **Public LB: v4 TIMED OUT** (submission 58437153 completed with no score, 12 h exceeded). Calibration: v3 at
  ~252 s/task on our 31B bench (projected 8.4 h / 120 tasks) finished; v4 at ~321 s/task (10.7 h) did not. So the
  scorer takes ~1.12x-1.43x our bench projection. **Rule until better calibrated: only submit configs whose bench
  projection is <= ~8.4 h (mean <= ~250 s/task on 31B dev24).** v4's lesson: the 60-call cap and the routine cost
  ~70 s/task; the time limit (7 min), not the call cap, has to carry the budget.

## v4b: v4a with temperature 0.2 (experiment, neutral)

- Variant `experiments/variants/v4b`, parent v4a, tag `exp/v4b`. Single change: `temperature 1.0 -> 0.2` (the public
  0.22 configs run 0.2; see competition-notes). 31B dev24 Kaggle run queued to start after the v4a run finishes, so
  the two arms run the same 24 tasks back to back. Target: paired compare with `v4a_31b_dev24` (solve rate, skill
  loads, malformed calls, timeouts, judge failure modes).
- **31B on Kaggle (`v4b_31b_dev24`, debug_run v7, 2026-11-16): 13/24** after local re-grade (Kaggle notebook 6/24);
  sampling hash confirmed (b39199dcd617, v4a 630056889710), leak audit clean.
- Three-way on the same 24 tasks: v3b 11 < v4a 12 < v4b 13, nested: the same 11 tasks solved by all three, v4a adds
  httpx_3672, v4b adds httpx_3672 + rich_4070; 11 tasks solved by none. +1 net vs v4a = noise by our rule.
- Behaviour vs v4a: timeouts 8 -> 5, cap hits 10 -> 12, text-only replies 4 -> 9, first edit call 12.4 -> 14.2,
  verify skill loaded 11 -> 7 tasks, 311 s/task (v4a 321 s). Low temperature repeats a failing call verbatim:
  fastapi_14266 / fastapi_15800 each sent the same malformed `run_skill_script` 3 times.
- Judge: fix-phase root causes 7 -> 4, `verify_irrelevant_tests` 4 -> 6 (secondary), `flow_malformed_call` appears.
- Verdict: temperature does not play a big role at 31B on dev24 (+1 task, mixed behaviour). Both v4a and v4b are too
  slow for the 12 h budget (~10.4-10.7 h projected vs the ~8.4 h bound).
- Learning: dev24 at 31B is bimodal: 11 tasks always solved, 11 never, ~2 borderline. Variants that change behaviour
  without changing ability move only the borderline tasks, so a single dev24 run cannot separate them.

## 2026-11-20: submission/ reverted to v2

- v4 timed out on the scorer, so `submission/` was restored to the v2 bundle (`git checkout v2 -- submission/`,
  skills removed): best scored version (0.15), fits the 12 h budget. The submission dataset still holds v4 until the
  next promotion re-uploads it; never submit without re-uploading.
- Next candidate: v4c = v4b fitted to the time budget (target bench mean <= ~250 s/task on 31B dev24).

## v5 = v4c submitted (2026-11-20)

- Promoted `experiments/variants/v4c` to `submission/` (tag `v5`) and submitted without the 31B dev24 time check
  (the debug-run push was blocked by a permission check; the user chose to submit directly). Risk: unmeasured mean
  time per task; v4b ran 311 s/task at 7 min / 60 calls / thinking 4096. The result doubles as the time check.
- 31B dev24 debug run `v4c_31b_dev24` (Kaggle, run afterwards), local Docker re-grade: **11/24** (v4b 13, v3b 11;
  Kaggle's own grade 5/24 differed on 6 tasks). 262 s/task incl. setup -> 8.7 h projected for 120 tasks. Mean calls
  24.8 (v4b 31.5), call-cap hits 10 (v4b 12). Lost vs v4b: requests_7328, rich_4070; no wins.
- Judge vs v4b: fix-quality labels unchanged (fix_incomplete 3, fix_wrong_detail 1, misread_spec 2);
  explore_over_exploration 0 -> 4 (rich_4070 among them), resolved_near_cap 2 -> 0, resolved_clean 4 -> 6.
  Reading: the tighter budget cuts the exploration-heavy tasks; it does not change fix quality.

## v5 / v5-skip / v6: tests first, after the K Prize 1st place (Agentless 1.5) (built 2026-11-20, E4B queue4)

- Source: the K Prize winner's pipeline (fail-to-pass tests generated first and kept only if they fail on the original
  code; P2P baseline; repair candidates; submit the one that fixes most F2P tests and breaks no P2P; skip when nothing
  reproduces; per-sample and global time guards) and the literature review's top-ranked verification ideas.
- `v5` (parent v4c): six-step routine with a reproduce step (`repro_gate.py`: must fail with an assertion before the
  edit, pass after; 2 bad attempts -> NO_REPRO), P2P baseline (`p2p_baseline.py save/check`), time checkpoints as
  fractions of the budget from `get_status` (30% reproduce, 60% first edit, 85% stop repairing), NO_REPRO = budgeted
  fallback edit.
- `v5-skip` (parent v5, single change): NO_REPRO = submit immediately (literal skip).
- `v6` (parent v5): SequentialAgent analyst -> ParallelAgent(fixer_minimal, fixer_broad) -> selector;
  `candidates.py` applies each SEARCH/REPLACE candidate in /workspace, runs repro + P2P, resets, picks.
- Global guard: not implementable inside the agent (no state across tasks); its equivalent is the bench rule
  (31B mean <= ~250 s/task) plus the per-task early exits.
- Spike (v6, E4B, rich_3905): pipeline, shared budget, parallel fixers and `candidates.py` work in the harness; E4B
  misspelled two skill names (SKILL_NOT_FOUND) and one fixer wrote sed syntax. Fix before the runs: prompts call the
  gate/baseline/check scripts directly (no `load_skill` needed) and carry the SEARCH/REPLACE format.
- Queue4 (E4B dev24, 12-min cap): v5, v4c (baseline), v5-skip, v6.
  **Stopped 2026-11-20 after 18/24 tasks of v5** (user decision: E4B cannot carry the tests-first routine).
  v5 E4B partial: 1/18 resolved (v3b E4B: 5/24); 13/18 hit the 12-min cap unsubmitted; repro gate 'before' calls:
  3 FAILS_AS_EXPECTED, 11 TEST_MISSING, 5 PASSES_ALREADY, 2 TEST_ERROR; 7 tasks reached NO_REPRO. Ollama latency drifted
  14 -> 50 s/call with swap near full, so the late tasks are also machine-slowed. v4c/v5-skip/v6 not run on E4B.
  Conclusion: E4B is not a usable proxy for tests-first; v5/v6 need a 31B run to be judged.

## v6 submitted untested (2026-11-21)

- User's call for the Nov 21 UTC slot: variant v6 as is, promoted to `submission/` (tag `v6`). Never run on 31B.
- Risk stated before submitting: the v4c submission (v5) was still PENDING after 12 h 40 min, past the 12 h limit;
  v6 makes more model calls per task than v4c (analyst + 2 fixers + selector) and the 6-min cap allows ~13 h if most
  tasks run to the cap, so a timeout (no score) is likely. A timeout still measures that the pipeline needs a
  smaller per-task budget; a score is the first real number for the K Prize style pipeline.
- `submission/` now holds v6; if it times out, restore the best scored bundle (`git checkout v3 -- submission/`, or
  v5 if it scores) before the next submission, and re-upload the dataset.
- v4c (submission v5) scored **0.12** (no timeout), so the overnight rule chose v6, not v6b. The overnight watcher
  failed: its Kaggle login expired after ~11.5 h (401 Unauthenticated from 15:57 UTC), so it never saw v4c finish
  and nothing was submitted overnight. v6 was submitted by hand at 21:49 UTC (ref 58688352). v6b was never uploaded.
  Lesson: a long-running watcher must re-authenticate on every check.
- Reading: v2 0.15, v3 0.13, v4c 0.12 are all inside the leaderboard noise (~1.5-1.9 tasks SD per reading; see
  experiments/literature_review/reports/Gold medal Gemma agent writeups.md).

## v7a / v7: run the issue's examples first (built 2026-11-21, from the gold write-ups)

- Source: experiments/literature_review/reports/Gold medal Gemma agent writeups.md (Moving Failures: experiment
  results in context 3.4% -> 35% on hard tasks; opt-in probes unused; single solver; flat args; 12 h fit).
- `v7a` (parent v4c): 5-min cap (worst case 11.3 h) + script args as an object of plain strings. Control for v7.
- `v7` (parent v7a): forced first call `issue_probe.py` with the statement verbatim: runs up to 3 Python examples
  from the issue on the unchanged code, compares with the output the issue shows, repo traceback frames ->
  locations, LOCATE of the names the issue uses (no docs copies, no generic names, long spans last); no example ->
  offers one model-written experiment; `after` re-runs them after the edit. Pass bar in v7/NOTES.md.
- Coverage: runnable examples in 14/129 public statements (task set issue_examples14), 30/45 OOD-45 statements.
- Offline check, no model (`check_probe`, local Python, reference fix): on issue_examples14, 3 VALID (an example
  shows the bug and changes with the real fix: fastapi_14479, rich_3052, rich_3894), 8 NO_SIGNAL (examples run but do
  not react: fastapi apps defined but never exercised, fragments), 3 NO_EXAMPLE (extractor rejects them). So on the
  public tasks the step can only matter on ~3 tasks; the user-style OOD-45 statements are where it could matter more.
- OOD-45, REPORT ONLY (frozen issue_probe, local Python, no model, reference fix; nothing tuned on it): VALID 4,
  CHANGES_ONLY 2, NO_SIGNAL 15, NO_EXAMPLE 6, ENV 18 (examples blocked by packages missing in the local Python). The
  ENV group decides the real rate; it needs each task's dependencies (Docker / scorer sandbox).
- E4B smoke 1 (`v7_e4b_smoke`, rich_3052 + fastapi_14479): object args accepted, but E4B passed only the issue title
  once and could not emit the call at all on the long fastapi statement (3 nudges, 0 tool calls). Fix (planned
  fallback, commit a84d78a): the first call passes the issue's Python code + optional expected output.
- E4B smoke 2 (`v7_e4b_smoke2`, same 2 tasks, copied-code first call): the step fired on both; fastapi_14479 showed
  the AssertionError with 5 repo frames (to analyze_param), rich_3052 the TypeError on `case_sensitive` and located
  Prompt.ask; after E4B's edit the re-run showed the change (rich: the error moved from ask() to __init__(): the
  fix was incomplete). 0/2 solved (E4B). Fix: examples run with no stdin (Prompt.ask would wait for input).
- **Probe session v7a vs v7** (Kaggle debug_run v9, 31B, issue_examples14, one run each, 2026-11-22; local Docker
  re-grade): **v7 10/14, v7a 9/14** (only diff fastapi_14297, an offline NO_SIGNAL task: likely not the step).
  Mean 215 s vs 238 s per task, timeouts 2 vs 4, calls 18.2 vs 22.6. Use check: issue_probe ran in 8/14 (first call
  7/14), showed the bug in 3, re-run after the edit in 8 (changed 8, now_expected 0). Judge (v7a -> v7):
  fix_incomplete 2 -> 0, flow_malformed_call 0 -> 2 (fastapi_5077, rich_3052), resolved 9 -> 10.
- **Verdict vs the pre-registered bar (>= +2 solves, step fires on >= 12/14): NOT MET.** +1 on 14 tasks is noise.
- Why the step fired on only 8: 5 calls were malformed: 31B put the long copied code first in a nested `args`
  object and the parser lost `file_path` / `skill_name` (4 tasks with no file_path; rich_3052 failed 10 times with
  "Argument 'skill_name' is required"). The hazard the gold write-ups describe, now seen in our own traces.
- Rework candidate v7b: write the example with `run_command` (flat string heredoc to /tmp/issue_example.py), then
  call the probe with a short `args={"file": "/tmp/issue_example.py"}`.

## v8 ladder (built 2026-11-24)

- Session 1 bundles: `v8` (R0: the public 0.22 "3 tweaks" recipe on Budget-Fit, credited; time not told, no
  get_status, 30-min ceiling), `v8r1` (tool trim), `v8r1wf` (write_file side test on wf4), `v8r2` (heredoc edits).
  Pass bars in each NOTES.md. Design and what is not tested: experiments/local_eval_harness.md "v8 ladder".
- Baseline behaviour of older bundles (analyze_run --ladder, 31B): malformed calls per task v4b 0.67, v4c 3.42,
  v7a 3.86; repeat submits per task v4b 3.67, v4c 2.96; edit_file failure rate v4c 0.62; tasks with the first
  successful edit after call 12: v4b 12/24, v4c 13/24.


### Session 1 results (Kaggle 31B, Docker re-grade incl. snapshots at minutes 4/6/8/10; leak audits clean)
| measure | v8 (R0) | v8r1 (R1) | v8r2 (R2) | v8r1wf (R1b, wf4) |
|---|---|---|---|---|
| resolved | **3/8** | 2/8 | 2/8 | 2/4 |
| solved by min 4 / 6 / 8 / 10 | 2/2/3/3 | 2/2/2/2 | 2/2/2/2 | 1/1/2/2 |
| mean s/task, calls | 316, 29.9 | 423, 31.5 | 308, 23.6 | 388, 25.2 |
| malformed calls/task | 0.62 | 0.62 | **0.12** | 0 |
| content errors/task | 2.0 | 1.75 | **0.12** | 0.5 |
| repeat submits/task | 0 | 3.12 | 4.38 | 0 |
| wasted call share | 0.10 | 0.19 | 0.17 | 0.05 |

- Solves: v8 = httpx_3672, requests_7328, rich_3905; v8r1 and v8r2 lose requests_7328 (v8r1 ran out of calls with a
  scratch `reproduce_bug.py` inside the repo; v8r2 judged fix_wrong_detail). 1 task difference is inside noise.
- R1 (tool trim): **dropped** in its current wording. Slower, more waste, and the heredoc instruction made the model
  write scratch scripts into /workspace, which then show in `files_changed` and cause delete-and-resubmit loops
  (up to 25 submits on rich_3905). Judge labels unchanged vs v8 except requests_7328.
- R1b: the model never used `write_file`, even on the two new-file tasks (fastapi_15280/14978 need a new docs_src
  file; neither run created one). No evidence that write_file adds value; no harm from having it either.
- R2 (heredoc edits): edit mechanics fixed (malformed 0.62 -> 0.12, content errors 2.0 -> 0.12, edit failures 0), but
  inherits R1's scratch-file loop (4.38 repeat submits/task). Promising; to be re-run with the loop fixed.
- Curve: every v8 solve is in the patch by minute 8; nothing gained after. Supports an 8-minute cap.
- Judge (v8 -> v8r2): resolved_inefficient 3 -> 0, fix-phase labels 3 -> 5; fixable_by prompt 7 -> 6.
- Fix before session 2: "scratch scripts only under /tmp; never create files in /workspace except source files the fix
  needs"; a firmer "after submit_patch succeeds, reply Done, never resubmit"; analyze_run first_edit_call must count
  heredoc edits (v8r2 shows 28 calls before the first edit, an artifact).

### Submission v7 = variant v8s (2026-11-24, ref 58838424)
- v8 with `max_time_minutes` 8 (was the 30-min ladder ceiling); prompt, tools and 40 calls unchanged; time not told.
  Replaces v6 in submission/. Submit notebook version 7; zip checked identical to submission/.
- **Result: timed out on the scorer (COMPLETE, no score), like v4 and v6.** probe8 ran 307-328 s/task at the 8 min
  cap; the scored runs were v3b 252 s and v4c 262 s per task incl. setup. Best real score is still v2 (0.15).

### Session 2 (pushed 2026-11-24, ladder notebook v2, commit 685561f): running
- Bundles (pass bars in each NOTES.md; design from reports/Prompting tricks for Gemma agent.md):
  `v8r2b` (R2 + patch hygiene) / `v8t2` (thinking 2048) / `v8v` (verify command with PYTEST_EXIT, v2 revived) /
  `v8o` (small tool outputs) on probe8, vs session 1's v8; `v8r5` (show the bug + before/after diff) on
  issue_examples14 vs v7a's run (data/runs/probe_v7_20261121/runs/v7a; weaker control, chosen to save quota).
- 46 task runs, ~4.5 h wall (~9 quota h). New analyze_run rows: tested after the last edit, could-not-run exits,
  /tmp run before the first edit, before/after diffs, mean tool output chars, long turns, max prompt tokens, new
  files in patches. Session 1 runs peak at ~14-15k prompt tokens (near the reported 14,336 compaction threshold).

### Compaction impact (2026-11-24, `analyze_run.py --compaction`, 12 graded 31B dev runs, 172 task runs, no OOD-45)
The scorer and our bench run ADK compaction at 14,336 prompt tokens: everything but the last 5 events is summarised
from text only (tool results dropped). Detected as a prompt-token drop after a turn >= 14,336.
- **Almost universal:** 143/172 task runs compact, first at call 17.4 on average (v8 family about call 15);
  52% of all calls run from a compacted prompt. Dropping 4 tool declarations (v8r1, -700 tokens) moved it only
  15.0 -> 15.6: tool output drives growth (about 600 tokens per call), not the base prompt.
- **Local damage is real:** event study around the first compaction (same tasks, 6 calls each side): failed-call rate
  0.074 -> 0.123 (0.07 -> 0.14 on the first two calls). The new errors are content errors (old_string not found,
  wrong path / line range: 2 in the 3 calls before vs 25 in the 2 calls after); format errors are unchanged. 30 of
  139 first post-compaction calls are an `edit_file`, i.e. the model edits from code that was just summarised away.
  It does not re-read to recover: re-reads of an earlier-read file are 0.27 per call before vs 0.26 after.
- **Solves barely move:** the naive gap (79% solved without compaction vs 44% with) is difficulty: compacted runs are
  long (34.5 vs 15.3 calls). Of 12 tasks with both compacted and non-compacted runs, the outcome flips in 1.
  "Edit before compaction" (52% vs 34%) is confounded the same way.
- **Verdict:** a moderate time/call tax (extra failed calls and repairs), not the main cause of failures. Worth cheap
  fixes (re-read the exact lines right before an edit, small outputs to delay it); do not expect a large solve gain.
  New `--ladder` rows: tasks that compacted, mean first compaction call, compacted tasks with an edit before it,
  lost re-reads per task.

### Session 2 results (Kaggle 31B, Docker re-grade incl. minutes 4/6/8/10; leak audits clean; judge on run folders)
| | v8 (s1) | v8r2b | v8t2 | v8v | v8o | v7a (old run) | v8r5 |
|---|---|---|---|---|---|---|---|
| tasks | probe8 | probe8 | probe8 | probe8 | probe8 | issue_examples14 | issue_examples14 |
| solved | 3/8 | 2/8 | 2/8 | 3/8 | 3/8 | 9/14 | **11/14** |
| by minute 4 | 2/8 | 2/8 | 2/8 | 3/8 | 2/8 | - | 11/14 |
| sec/task | 316 | 335 | 377 | 354 | 308 | 238 | 223 |
| wasted call share | 0.10 | 0.04 | 0.45 | 0.17 | 0.15 | 0.24 | 0.10 |
- probe8 solves the same 2-3 tasks in every bundle (httpx_3672, rich_3905, +requests_7328); the judge labels the
  rest understand_misread_spec / fix_incomplete in every bundle: hygiene rungs cannot move them.
- **v8r2b keep** (base): 0 repeat submits, 0 malformed, 0 stray files, 5/8 tested after the last edit; -1 solve
  (requests_7328) within the guard.
- **v8t2 drop**: two edit_file loops (61 and 65 calls missing old_string; malformed calls do not count against the
  40-call cap, they only burn time), slower.
- **v8v keep**: only rung with 3/8 by minute 4; 3 syntax checks, 2 tasks saw failing tests; one 29-call submit loop
  (the fast-exit bug v8r2b fixes, so stack them).
- **v8o drop for now**: output -10% only, first compaction 15.0 -> 15.4; one 25-call edit_file loop.
- **v8r5 keep (strongest lead)**: 11/14 vs v7a 9/14 (all of v7a's + fastapi_14297, fastapi_5077), all by minute 4;
  14/14 ran a /tmp repro before the edit and tested after it; compaction 9/14 vs 13/14. Weak comparison
  (different bundle, earlier session, task set chosen for runnable issue examples).
- Grading: Docker and the notebook disagree on httpx_3672 in every bundle (Docker: solved): check before trusting.
- Judge bug found: judging `<run>/regraded` sees no trace or patch (garbage labels); judge_traces now refuses it.
- Next (needs approval): session 3 = stack v8r2b + v8v + v8r5 (+ re-read before edit), probe8 + issue_examples14.

### Session 2 deep dive: why v8r2b, v8v and v8r5 fail (14 failed task runs, read call by call + hidden test output)
| Cause | Cases | What happened |
|---|---|---|
| Hidden test wants what the issue never says | 3: rich_3535 (x2), fastapi_14479 | box-drawing chars in the fast path; merged PR reworded the message the issue quotes |
| Under-scoped fix, submitted early with budget left | 5: fastapi_14448 (x2), fastapi_14986 (x2), rich_3052 | verified only with its own repro, which encodes its own reading: tested internal predicates instead of the endpoint path (14448, misses the gen / async-gen cases), escaped quotes in URLs instead of `<`/`>` in configs (14986), accepted any case but returned the user's text instead of the canonical choice (3052). Each ended 1-4 hidden tests short |
| Over-broad fix | 3: fastapi_15763 (x2), requests_7328 v8r2b | deleted a validation check instead of narrowing it; did the "ideally ... breaking change" the issue rules out (and changed `>=` to `>`) |
| Too big for 40 calls | 2: rich_4070 (x2) | 30-hunk multi-file refactor; v8r2b submitted an IndentationError (no syntax check), v8v removed imports without re-adding them (NameError) |
| Debugging loop across compactions | 1: fastapi_14616 | re-walked the same 3-file chain after each of 3 compactions; one `is` vs `isinstance` from the fix |
- Submitting early is the main failure: in v8r2b, 4 of 6 failures stopped at 13-24 calls, sure they were done.
- Compaction, seen in the traces: the summary comes back as a user message ("I saw it in the 'Key Findings'
  provided by the user", 14616); after compaction the model re-walks known chains (14616), pages through a huge
  docstring for 15 calls (15763), or its edits stop matching (rich_4070).
- Time sinks: one 240 s command timeout (own repro with an infinite loop, 14448: a third of the task); single
  turns of 80-120 s (3-4k thinking tokens); after the fix passed, 28 more calls of wandering (15763 v8r2b).
- v8r5's solves are short: 8 of 11 solved within 22 calls, 5 of 11 before any compaction.

### Submission v8 = variant v8r5s (2026-11-25)
- v8r5 with `max_time_minutes` 5 (was the 30-min ladder ceiling); prompt, tools, 40 calls and sampling unchanged.
  Replaces v8s in submission/.
- Why: in session 2 every solve of v8r2b, v8v and v8r5 had landed by minute 4.
- Time projection for 120 tasks (session 2 durations capped at 5 min): 6.3 h (v8r5's tasks) to 8.6-9.1 h
  (probe8-like tasks).
  - Scored, projected the same way: v3b 8.4 h, v4c 8.7 h.
  - Timed out: v8s 10.2-10.9 h, v4a 10.7 h.
  - Moderate timeout risk, accepted by the user over 4 min (7.3 h at most).
- Submitted 2026-11-26 02:31 UTC, ref 58921970; dataset version "submission v8 369aec7"; submit notebook v8
  (zip checked identical to submission/). Score: **0.15** (ties v2; finished inside 12 h).

### Submission v9 = variant v8r5s6 (2026-11-27)
- v8r5 with `max_time_minutes` 6; everything else as v8. Chosen by the user over s3r0s at 5 min (prepared,
  committed, not submitted), for more time per task.
- Time projection for 120 tasks (session 2 durations capped at 6 min, incl. setup): about 6.6 h (v8r5's tasks) to
  9.6-10.2 h (probe8-like tasks); the upper end overlaps where v8s and v4a timed out. Real timeout risk, accepted.
- Submitted 2026-11-27 15:03 UTC, ref 59007533; dataset version "submission v9 dc225e2"; submit notebook v9
  (zip checked identical to submission/); tag v9. Score: **0.15** (same as 5 min: time is not the lever).

### Submission v10 = variant v8r5c (2026-11-28)
- v9 with one change: the show-bug step uses the s3r1c cases template (expected value mandatory, `CASE .. -> PASS/FAIL`
  lines), and the before/after diff runs the cases. Same caps as v9. No skill scripts.
- Evidence: ladder session 3 traces (cases with an expected value -> FAIL -> the fixing edit, 3 runs, all solved).
  Not run on a model as a bundle; commands unit-tested. Submitted at the user's request, tag v10, dataset version
  "submission v10 f2d5319", submit notebook v10 (zip identical). Score: **0.15**.
- Retrospective of every variant: `experiments/reports/Retrospective of all variants.md`.

## Ladder session 3 (built 2026-11-25): bookkeeping in scripts
Design: `experiments/reports/Session 3 implementation design.md` (§7 bundles, §5 test levels); plan approved
2026-11-25 including the Kaggle runs L2 (now) and L3 + a teacher-yield check (after the quota refresh), not a submission.
- Bundles (one change each, single LlmAgent, tools run_command / read_file / edit_file / submit_patch, 40 calls,
  15-min ladder ceiling): `s3r0` stacked prompt (v8r2b + v8v + v8r5 + re-read before edit), `s3r1c` cases template +
  extended verify + notes as copy-paste commands, `s3r1` the same logic as the `fix-loop` skill script (`fixloop.py`
  start / repro / verify), `s3r2` + clock and computed NEXT lines, `s3r3` + contract, examples E1-E3 and playbook lines.
- Task set `s3mix8` (T1-style, fixed seed): 3 sometimes solved, 3 never run on 31B, 2 never solved; httpx_3672
  excluded (Kaggle and local grades disagree).
- L0 (unit, synthetic): fixloop spec 61 tests (CASE lines incl. empty messages, before/after, NEW vs PRE-EXISTING,
  every NEXT rule on a fake clock, output < 5,000 chars, copies differ only in flags); s3r0 / s3r1c commands pinned;
  new analyze_run measures (fixloop calls, CASE FAIL before edit, empty errors, NEXT obeyed, seconds after the first
  pass, gold-file step measures) and judge facts. Found by tests: an `input()` prompt hid the next CASE marker; a
  builtin's exception pointed at our runner. Found by reading the harness: the subprocess sandbox (Kaggle ladder)
  rewrites "/tmp" only in command text, so fixloop reads TEST_TMPDIR / TMPDIR (docker scorer: TEST_TMPDIR=/tmp).
- L1 (local E4B, mechanics only; 7 runs: s3r1 / s3r1c / s3r3 on rich_3905 + requests_7328 in docker, s3r2 on
  rich_3905 in the subprocess sandbox): no harness errors; run_skill_script works without load_skill with list args;
  fixloop finds the workspace and the model's /tmp in both sandboxes; patches hold only source files; notes print
  back; snapshots carry full git history (requests: 6,427 commits up to base_commit, no later ones). E4B mostly
  skipped start / repro (no claim about 31B). Fixed from these traces: verify given a source file ran pytest on it
  (exit 5) -> now runs its closest test; verify with no test -> the changed file's closest test; the clock started at
  the first fixloop call -> now at the harness's _swegemma_baseline commit; E4B twice put a repo file in `file_path`
  -> one prompt line ("file_path is always scripts/fixloop.py").
- L1b (local E4B, mechanics only; 16 runs: s3r1c / s3r1 / s3r2 / s3r3 on requests_7433, rich_3894, fastapi_14297,
  fastapi_12942, docker; run after the L2 push, so nothing here changed the L2 bundles). requests_7433 solved by all
  four, the rest by none (E4B, no claim about 31B).
  - Works: NEXT lines were obeyed in 5 of 6 cases on s3r2 (submit after a pass, repair 1 and 2, stop repairing);
    the clock started from the baseline commit; NEW vs PRE-EXISTING split shown correctly (rich: 7 NEW).
  - Argument mistakes: s3r3 sent nested lists (`[["start", "x"]]`) 5 times and a bare path twice; s3r2 put a repo
    file in `file_path` twice despite the prompt line, and once dropped the subcommand. Every one got only the
    usage line, so the model gave up on the script. E4B never called `repro`; the s3r3 contract was never written.
  - Script bugs (affect 31B too): `closest_test` accepts any .py under tests/ (picked
    `tests/test_pydantic_v1_v2_multifile/modelsv2.py` -> exit 5); verify with a test file that does not exist
    runs it anyway (exit 4) instead of the closest test; `start <path>` greps the path text (0 hits).
  - The s3r1c template ran once (rich: none), and then E4B lost most calls to `edit_file` old_string misses
    (up to 5 per task), as in session 2.
  - Session 4 fixes (after L2, on the kept rungs only): closest_test only on test_*.py / *_test.py; a missing test
    file falls back to the closest test; tolerate a list-in-a-list, a space-joined string and a missing subcommand
    (a path means `start`, the default otherwise `verify`); the usage line prints one exact example call;
    `start <path>` searches by file. Each fix gets a unit test first.
  - Deep dive (judge + hidden test output; 31B solved these tasks 9/13, 10/10, 8/13 and 7/10 in past runs, so
    E4B is the limit here). The three failures are the same in all four bundles: fastapi_12942 wrong file
    (locate_wrong_file 4/4), fastapi_14297 Union unwrapped without get_origin (fix_wrong_detail; the hidden test
    raises the same TypeError the issue shows), rich_3894 dropped `name or` (fix_broke_existing; verify showed the
    7 NEW failures every time). Two of these were catchable by the loop: on 14297 no bundle ran the issue's example
    after the edit (s3r1: verify ran a non-test file; s3r2/s3r3: bad arguments), and on rich s3r2 reached a
    passing verify only by reverting to the original code, then re-applied the broken edit.
  - Design gaps for session 4: a verify pass with CASES 0/0 says nothing about the bug, so NEXT should ask for
    one case from the issue before submit when time allows; verify should save the diff at each pass and the stop
    rule should restore the best passing state when the current one is worse.
  - Analysis fix: `pytest_calls` / `pytest_exits_seen` now count fixloop verify (its own VERIFY line only), so judge
    facts no longer say "no test run" for script bundles (removed the s3r1 fastapi_12942 conflict).
- L2 (Kaggle 31B, s3mix8, ladder notebook v3; re-graded in Docker incl. minutes 4-15; leak audits clean; judge on
  every bundle). Full report: `experiments/reports/Session 3 ladder results.md`.
  - 7 of 40 task runs lost to a model-server hang (zero calls, 15-min ceiling): fastapi_14616 for s3r1-s3r3 and
    rich_3052 for all. On the 6 common tasks: s3r0 3, s3r1c 2, s3r1 3, s3r2 4, s3r3 3 solved; each bundle solves a
    different subset (variance > rung effect).
  - Pass bars: s3r0 pass; s3r1c, s3r1, s3r2, s3r3 fail. Cause for the script rungs: 31B quoted every argument on the
    first call (`'"start"'`, `'"scripts/fixloop.py"'`) in all 10 task runs that called the script, then dropped it;
    verify ran in 2 tasks, the contract was written in 1.
  - Worked: the s3r1c cases template is used (5 of 7 tasks); with an expected value it showed the bug and both such
    tasks were solved. Empty errors gone. Localization fine (gold file read first in 6-7 of 7).
  - Decision: keep s3r0; drop s3r1-s3r3 as built; no submission from session 3 (v8 score pending).

## LoRA self-distillation for v10 (2026-12-01, plan approved 2026-11-30; submission pre-authorized if the bar is met)
- Data: `build_sft_data.py` rebuilds solved 31B trajectories in the v10 setting (v10 prompt, budget lines, code tools
  section, public hints only), cut at the first compaction or after the first successful submit; tools exported from
  the compiled v10 bundle (`export_tool_schemas.py`). Held out: lora_heldout10. Pool: 36 examples over 21 tasks at
  3 per task, 21 at 1 per task (the setting used, for task variety within the time budget).
- Teacher run: v10t (= v10) with a privileged hint (gold files, added test names) on lora_teacher40, ladder notebook
  v4, pushed 2026-12-01 02:59 UTC.
- Smoke runs (lora_train notebook v1-v10), what each one taught:
  - libraries, weights and template work offline: peft 0.22 (our wheel) + transformers 5.13.1 load the QAT model as
    Gemma4ForConditionalGeneration (decompressed to bf16, ~60 GiB); the chat template keeps each turn's reasoning in
    the history and is prefix-consistent, so one sequence per trajectory matches what vLLM sees;
  - bf16 training does not fit 4x L4 at 14-16k tokens: device_map='auto' sizes the compressed weights (fix: plan on
    an empty bf16 copy, whole decoder layers per GPU); logits over the 262k vocabulary (fix: chunked loss on trained
    positions only); MLP intermediates (fix: chunked MLP); backward still needed ~7 GB per GPU;
  - QLoRA works: projections converted to NF4 after loading (4-7 GiB per GPU), 16k-token steps train;
  - vLLM serves the adapter (main_lora, rank 16, 490 MB) next to the base model and it changes the output: the layer
    names map. lr 1e-3 broke the model (loss 20, garbage calls); lr 1e-4 keeps well-formed calls;
  - speed: ~280 s per 16k-token step (naive pipeline over 4 GPUs, NF4), so the full run is time-capped (1 epoch,
    170 min, ~38 samples).
- Teacher run (v10t, lora_teacher40, ladder v4, Docker re-grade; leak audit clean; no server hang): 10/40 solved with
  the privileged hint (Kaggle's notebook said 6). Only 2 survive the hint filter: 8 of 10 name the hidden test
  functions from the hint in their reasoning or commands ("But the hint says..."). Lesson: a teacher hint must not list
  test names; files only. Teacher yield after filtering: 2/40.
- Full training, first try (lora_train v11, 06:37 UTC): failed. It mounted the previous dataset version (36 examples;
  the new version was still processing when the kernel started) and ran out of memory on GPU3 in an unchunked MLP
  (mlp_chunk 0, dropout 0.05). Fix: wait for the dataset to be ready, mlp_chunk 4096, dropout 0, 150-min cap.
- Full training (lora_train v12, 07:09 UTC, ~97 min of training): 23 examples over 23 tasks (21 pool + 2 teacher),
  332k tokens, 81.6k trained; QLoRA NF4 rank 16 / alpha 32, 1 epoch, accum 4 = 6 optimizer steps, lr 2e-4 cosine.
  Step losses 0.12, 0.25, 0.12, 0.10, 0.06, 0.42 (the last step is one long 16k example). Sanity compare on three
  training tasks: every LoRA call well formed; the base model split a heredoc argument into a stray key once.
- Evaluation (ladder session loraeval, notebook v6, 09:13-11:02 UTC; v5 failed in setup: the notebooks' guard rejected
  any session with an adapter bundle next to another bundle, now "at most one adapter bundle"). v8r5c (= v10) vs
  v10lora on lora_heldout10, same session, tasks interleaved. Docker re-grade; leak audits clean.

  | measure | v10 | v10lora |
  |---|---|---|
  | resolved (Docker) | 4/10 | **7/10** (wins: fastapi_5077, fastapi_14616, fastapi_14605; losses: none) |
  | format errors per task (analyze_run's "malformed") | 7.5 | **0.0** |
  | tasks in a format-error loop (>= 5 identical broken calls) | 3 (49, 17, 8 repeats) | **0** |
  | malformed calls (TraceSummary count) | 0.4 | 0.0 |
  | edit_file failure rate | 0.7 | 0.1 |
  | wasted call share | 0.3 | 0.1 |
  | mean calls / s per task | 25.5 / 291 s | 25.0 / 298 s (+2.3%) |
  | judge primary labels | 2 flow_malformed_call, locate_never_found, fix_wrong_detail, edit_broken_syntax, env | budget_timeout, explore_over_exploration, env |

  Judge (`--compare`): flow_malformed_call 2 -> 0, resolved 4 -> 7 (5 of 7 `resolved_near_cap`), fixable_by moves from
  prompt/skill to budget. budget_timeout and explore_over_exploration already appear in v10's own labels (secondary),
  so no new failure mode.
- Mechanism (analysis 2026-12-01): v10 falls into format-error loops (an edit_file call loses `old_string`, then the
  same broken call is repeated up to 49 times). Base rate on v10t (= v10, 40 tasks): 10/40 tasks; here 3/10; adapter
  0/10 (~6% chance by luck at a 25% rate). Across all graded non-OOD 31B runs, loop tasks solve 32% (11/34) vs 46%
  (127/274) without. Two of the three wins (fastapi_14605, fastapi_5077) were v10 loop tasks; fastapi_14616 was a
  wrong-detail fix in v10 (likely sampling noise). Expected LB effect of removing loops: ~+3 points on our bench
  scale (25% of tasks x 14 points), smaller on the LB; the 7/10 vs 4/10 overstates it.
- Bar: solves >= v10 (7 vs 4) yes; malformed / format errors not higher (0.0 vs 7.5) yes; s/task <= v10 x 1.1 (298 vs 320) yes;
  absolute ~255 s: not met, but v10 itself takes 291 s on these tasks and finished on the LB, so the absolute number
  (calibrated on dev24) does not transfer to this harder set; no new judge failure mode yes. Judged a pass.
- Caveats: held-out tasks come from the same 4 public repos as the training data (hidden set: private repos); 10 tasks
  only; time risk for the 12 h limit is small (+2.3%) but not zero. A timeout costs the slot only: v10 stays at 0.15.

### Submission v11 = v10 + LoRA main_lora (2026-12-01, ref 59202936)
- `submission/` = the evaluated bundle exactly (v10lora + `adapter: main_lora` + adapter from lora_train v12; sha256
  of adapter_model.safetensors ee837bd8...). Adapter files gitignored (`submission/adapters/`). Commit 6e40a4d, tag v11,
  dataset version "submission v11 6e40a4d (v10 + LoRA)", submit notebook v11, Kaggle zip identical to the local one
  (430 MB). Score: **public 0.13, private 0.10** (v10: 0.15 / 0.10). Scored in ~2 h, no timeout.
- Verdict: the held-out gain (7/10 vs 4/10) did not transfer. 0.13 vs 0.15 is about one task on the public split, within
  noise, but there is no sign of the expected +3 points. Likely: the held-out tasks shared the training repos, and
  removing format loops is worth less than a solve on hidden repos where the remaining failures are fix quality.
  User's call (2026-12-01): no further LoRA run.
- Scores now shown with private column (2026-12-02): v8 0.15/0.15, v9 0.15/0.15, v10 0.15/0.10, v11 0.13/0.10,
  v5 0.12/0.15, v2 0.15/0.12, v3 0.13/0.08, v1 0.13/0.12.
