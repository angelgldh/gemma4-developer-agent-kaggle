# Solving hints for small-model coding agents: our own evidence plus the literature

Scope: declarative "solving hints" (prompt rules, command templates) for the Gemma 4 31B 4-bit ADK agent: about 40 calls and 8 minutes per task, tools `run_command`, `read_file`, `edit_file`, `write_file`, `submit_patch`. The question is whether to bring back v2's visible-exit-code verify step, and which similar hints to test. The earlier reports are cited, not repeated: [Fix quality for small coding models](../../reports/Fix%20quality%20for%20small%20coding%20models.md), [Gold medal Gemma agent writeups](../../reports/Gold%20medal%20Gemma%20agent%20writeups.md), and the notes in `research_notes/Coding agents for small models/` (`tools_prompts_pitfalls.md`, `verification_and_test_time_scaling.md`).

Own-trace counts marked "(trace count, this note)" come from a read-only scratch script. It ran `utils.analyze_run.TraceSummary` over `data/runs/<run>/**/traces/` and joined the Docker re-grade `regraded/summary.csv`. Only counts and task ids were extracted. Definitions:
- "tested": a `run_command` containing `pytest`/`unittest` before the first `submit_patch`.
- "red": that output matched `N failed`, `FAILED`, `ERROR`, `Traceback`, `ImportError` or `ModuleNotFoundError`. This is a coarse regex and over-counts environment errors as red.

## Q1. What was v2's verify hint, what did it measure, and why is it not in v8?

### Takeaway
v2 changed one thing. The verify step got a test command that prints the real pytest exit code (`; echo "PYTEST_EXIT=$?"` before `tail`, no `-x`), plus a soft "do not submit while your change breaks existing tests" rule. Its measured effect on solves is inside noise: E4B dev12 went from 1 to 2, the LB from 0.13 to 0.15, and v2 was never A/B'd at 31B. Its mechanism evidence is real but comes from E4B: patches stopped breaking 12-63 existing tests. The hint survived through v3b and the v4/v4c verify skill. v8 dropped it only because v8 copies the public 0.22 recipe wholesale as the ladder baseline (R0). That recipe says "existing tests may be broken … IGNORE IT" and uses a bare `pytest … -k`. No ladder rung tests the hint back. In v8 the agent ran a test before submitting in only 1/8 tasks.

### Cited Findings
- **Exact v2 wording** (step 3, Verify, from `git show v2:submission/prompts/system.md`):
  > Run only that file, saving output, then print the exit code and the end: `python -m pytest tests/test_x.py -q > /tmp/out.txt 2>&1; echo "PYTEST_EXIT=$?"; tail -n 40 /tmp/out.txt`. Command output is cut after the first 5000 characters, and pytest prints its result at the end. `PYTEST_EXIT=0` means all tests passed; any other value means some failed or could not run (the tool's own exit code is not the test result). … If tests fail, read the failure lines (`grep -E "FAILED|ERROR|Error" /tmp/out.txt | head -20`) and fix your change. Do not submit while existing tests fail because of your change, unless the task explicitly changes the behaviour they check. Only if you are unsure whether a failure existed before, check with `git stash; <same pytest command>; git stash pop`.

  The step also had a "find the related existing test file" `find … | grep -i keyword` line, an optional /tmp check script written via heredoc, and pacing ("Verify (2-4 calls)", "Submit by call 20").
- **Why v2 was made.** v1's command `pytest … > /tmp/out.txt 2>&1; tail -n 30 /tmp/out.txt` reported tail's exit code, which is always 0. `-x` also stopped at the first failure. In `v1_e4b_dev12_r1`, rich_3061/3296/3454/3675 saw exit 0 and submitted patches that broke 12-63 existing tests — [submissions_tracker.md, v1 learnings](../../../submissions_tracker.md)
- **v2 measurements:**
  - E4B dev12: 2/12 vs v1 1/12 (+1 win requests_6592, 0 losses). Within noise, since v1-vs-v1 noise was not measured.
  - Public LB: 0.15 vs v1 0.13. Identical submissions measured 0.06-0.12, so this is also noise.
  - 31B dev12 (re-graded): 6/12, with no 31B v1 run on the same 12 tasks.
  - 31B OOD-45: 28/31, near the ceiling.

  — [submissions_tracker.md, v2](../../../submissions_tracker.md)
- **v2 mechanism evidence (E4B).** Where the agent reached the test step, its patches no longer broke existing tests. rich_3296 went from 20 failed (v1) to 1 failed / 23 passed. rich_3675 went from 63 failed to 1 failed / 98 passed. The remaining failure in each was the new hidden test. "The agent never actually saw `PYTEST_EXIT` != 0 and never used `git stash`, so the 'fix before submitting' rule is untested" — [submissions_tracker.md, Learnings (v2 local run)](../../../submissions_tracker.md)
- **The hint persisted after v2:**
  - v3b kept it and prefixed `python -m py_compile path/you/edited.py &&`.
  - The v4a/v4c skill `step4-verify-change-with-targeted-tests-in-tmp` kept `echo "PYTEST_EXIT=$?"` and added the meaning of exit 5 (nothing collected) and exits 2/4 (could not run: fix the command). It reintroduced `-x`.

  — `experiments/variants/v3b/prompts/system.md`, `experiments/variants/v4c/skills/step4-…/SKILL.md`
- **v8 replaced it.** v8 = R0 "the public 0.22 recipe … Prompt, sampling and tools copied from that notebook". Its step 3: "Run ONLY Targeted Tests … (e.g. `pytest tests/test_target.py -k test_feature`) … Be Aware That Existing Tests May Be Broken … If an existing test fails due to pre-existing repository issues or missing fixtures, IGNORE IT." There is no exit-code template and no output redirect — `experiments/variants/v8/NOTES.md`, `experiments/variants/v8/prompts/system.md`
- **The ladder does not include the hint.** Rungs: R1 tool trim, R2 heredoc edits, R3 call plan, R4 tool-usage guidance, R5 show the bug, R5b tests-first, R6 thinking/announced time/footer. "Single-call prompt tuning" is listed as deliberately not tested — [local_eval_harness.md, v8 ladder](../../../local_eval_harness.md)
- **Harness facts that shape the hint:**
  - `run_command` returns the command's own `exit_code` (`status: error`, `details.exit_code`). So a bare un-piped pytest does show its exit code. v1's problem was the `; tail` pipeline.
  - stdout/stderr are truncated to 5,000 characters. The v2 prompt says the head is kept, so pytest's final summary line can be lost on long output; this is the reason for the redirect + `tail` pattern.

  — `data/HARNESS_README.md` §6.1 (run_command)
- **Grading** counts a task as resolved only if every FAIL_TO_PASS and PASS_TO_PASS test passes. Breaking an existing test is therefore fatal even if the new behaviour is right — [competition-notes.md](../../../../.claude/competition-notes.md) (line "Resolved iff exit code 0 …")
- **31B test behaviour by run** (trace count, this note):

  | run | tasks | resolved | tested before submit | never tested | `PYTEST_EXIT` marker seen | last test "red" (of which resolved) | edited after a red marker |
  |---|---|---|---|---|---|---|---|
  | v2 31B dev12 | 12 | 6 | 6 | 6 | 6 | 4 (3) | 1 |
  | v3b 31B dev24 | 24 | 11 | 12 | 12 | 11 | 4 (3) | 2 |
  | v4a 31B dev24 | 24 | 12 | 14 | 10 | 9 | 3 (3) | 1 |
  | v4b 31B dev24 | 24 | 13 | 13 | 11 | 4 | 1 (1) | 0 |
  | v4c 31B dev24 | 24 | 11 | 11 | 13 | 8 | 3 (2) | 0 |
  | v8 (ladder s1, probe8) | 8 | 3 | 1 | 7 | 0 | 1 (1) | 0 |
  | v8r1 | 8 | 2 | 3 | 5 | 0 | 0 | 0 |
  | v8r2 | 8 | 2 | 2 | 6 | 0 | 1 (0) | 0 |

  - Exit codes seen in v2-v4c markers: mostly 0 and 1, plus a few 2 (collection errors).
  - Any execution after the first edit (pytest, `python -c`, a /tmp script): v4c 20/24 tasks (py_compile in 10/24), v8 3/8 (py_compile 0/8), v8r1 3/8.
  - The v8r2 count (1/8) is unreliable, because analyze_run's first-edit detection misses heredoc edits, as the tracker already notes.

### Inferences
- The visible exit code did what it was built for at E4B: it stopped silent regressions. At 31B it was never isolated. Its known solve effect (+1 task, +0.02 LB) is noise, so "bring back v2" should be judged as a behaviour change, not a score claim.
- At 31B the hard "do not submit while red" half rarely fires. The agent edits after a red marker in 0-2 tasks per run. When the last test is red, the task was usually resolved anyway: 3/4, 3/4, 3/3, 2/3. Most "red" endings on public tasks are therefore environment or pre-existing failures (exit 2, the missing httpbin fixture, import errors), not regressions. A hard gate would mostly cost calls; a soft rule that separates "could not run" from "failed" is the right shape.
- v8's real gap is not the missing exit code. It is that v8 rarely tests at all (1/8 tasks before submit) and never syntax-checks. That gap is larger than v1→v2's: v1 at least ran tests in 10/12 E4B tasks. On the scorer, which checks PASS_TO_PASS, untested patches that break neighbouring tests are a plausible hidden loss that probe8 (8 tasks) cannot show.
- v8's sample command `pytest tests/test_target.py -k test_feature` has no redirect. On long output the 5,000-char head cut can hide the summary line, the same failure mode v2 fixed from the other side.

### Gaps
- No 31B A/B of v1 vs v2 on the same tasks exists, so the 31B effect of the hint is unmeasured.
- The "red" regex cannot separate pre-existing failures from regressions. Doing that needs a before/after diff of FAILED lines, which no run recorded.
- v6's leaderboard score is still listed as "pending" in the tracker, so its effect is unknown here.

## Q2. Every other solving hint we tried, and its measured effect

### Takeaway
Hints that change what the model sees or how a call is shaped measurably moved behaviour: exit code, heredoc edits, copied-code probe, tool call every turn. Hints that add a required step to a list were mostly ignored or cost more time than they returned: the /tmp check, the tests-first gate on E4B, skills on demand. None moved solves beyond noise (±1 task on dev24/probe8/issue_examples14). The time budget killed one version (v4).

### Cited Findings
All entries are from [submissions_tracker.md](../../../submissions_tracker.md) unless noted.
- **v1 reading and pacing rules** (spec framing, literal names, locate by call 6, edit by 12, submit by 20): LB 0.13. The 31B agent "almost never runs the existing test files (pytest run in 1 of 8 tasks), despite the prompt asking it to". This is the same pattern v8 shows now.
- **v3a, mirror the closest existing feature + required /tmp behaviour check:** neutral, not kept. The check was followed in 2/24 tasks "even when phrased as required". It cost about 3 calls and 80 s per task. The lesson recorded: "E4B ignores 'required' steps placed mid-list in a long prompt … it needs a structural slot".
- **v3b, tool call every turn + narrow reads + small edits + `py_compile` before tests:**
  - E4B: timeouts 5→2, empty patches 4→2, text-only turns 14→9, tasks that saw failing tests 3→7, solves 5→5.
  - 31B: 11/24, behaviour unchanged (first edit 13.6 vs 13.8, cap hits 5 vs 5).
  - LB 0.13.
  - "the model still sees failing tests (7 tasks) and submits anyway … Next lever is what to do after a red test".
- **v4a, five-step routine + skills + helper scripts (`find_related_tests.py`, `check_patch.py`), 60 calls:**
  - 31B 12/24 (+1, noise); empty patches 4→0; "submitted after failing tests" 5→3; timeouts 3→8.
  - Judge: budget-phase root causes 3→0, fix-phase 4→7.
  - Timed out on the scorer (no score).
- **v4b, temperature 0.2:** 13/24 (+1, noise). Low temperature "repeats a failing call verbatim" (the same malformed call 3 times). `verify_irrelevant_tests` 4→6.
- **v4c / v5 submission, time-fit** (thinking 2048, 40 calls, 6 min): 11/24, LB 0.12. `explore_over_exploration` 0→4.
- **v5 tests-first repro gate** (E4B only, stopped at 18/24): 1/18 solved, 13/18 hit the cap unsubmitted. Repro 'before' statuses: 3 FAILS_AS_EXPECTED, 11 TEST_MISSING, 5 PASSES_ALREADY, 2 TEST_ERROR. "E4B is not a usable proxy for tests-first"; never run at 31B.
- **v7 forced issue probe** (run the issue's own examples first), 31B issue_examples14:
  - 10/14 vs control v7a 9/14 (the difference is on an offline NO_SIGNAL task).
  - The step fired in 8/14 and showed the bug in 3.
  - Judge: `fix_incomplete` 2→0, `flow_malformed_call` 0→2 (nested args lost `file_path`/`skill_name`).
  - Pre-registered bar not met.
  - Offline check: only 3/14 public tasks have examples that react to the real fix.
- **v8 ladder session 1** (31B probe8):
  - R0 v8 3/8, R1 tool trim 2/8 (dropped), R2 heredoc edits 2/8, R1b write_file never used.
  - R2 cut malformed calls 0.62→0.12 per task and content errors 2.0→0.12, with 0 edit failures. But it inherited R1's scratch-file loop: 4.38 repeat submits per task. In v8r1, the heredoc hint made the model write `reproduce_bug.py` inside `/workspace`, which shows in `files_changed` and causes delete-and-resubmit loops (up to 25 submits).
  - Every v8 solve was in the patch by minute 8.
- **Baselines from older bundles** (analyze_run --ladder, 31B): malformed calls per task v4b 0.67, v4c 3.42, v7a 3.86; repeat submits per task v4b 3.67, v4c 2.96; edit_file failure rate v4c 0.62 — [local_eval_harness.md, v8 ladder](../../../local_eval_harness.md)
- **Trace audit across 124 31B runs:** about 22% of calls wasted. 38% of `edit_file` calls were malformed (a long string swallows the next parameter); `write_file` failed 97/99 times (writes to /tmp); skills cost about 1 call in 7 with no gain — [local_eval_harness.md, v8 ladder](../../../local_eval_harness.md)
- **Cross-competition lesson:** "Being shown things works only for reads; instructions rarely work". Repeating a decision from the same context repeats the mistake — [Gold medal writeups report](../../reports/Gold%20medal%20Gemma%20agent%20writeups.md)
- **Stray files:** `submit_patch` includes untracked files (a core dump made a 10 MB patch that failed `git apply`). Backlog candidate: `git status --short` before submit — [backlog.md](../../../backlog.md)

### Inferences
- The hints that worked share one property: they are a literal command or call shape the model copies (the `PYTEST_EXIT` line, the heredoc edit, `py_compile &&`). Hints phrased as an extra obligation did not work ("required /tmp check", "do not submit while red", "load skill X"). New hints should be written as templates inside an existing step.
- Every behaviour win had a side effect that needed a second rule: heredoc → scratch files in `/workspace` → resubmit loops; skills → time; low temperature → repeated malformed calls. Any rule that asks for scratch scripts needs the "/tmp only, never in /workspace" and "submit once" rules beside it.

### Gaps
- No per-hint 31B measurement exists for the `py_compile` prefix alone, or for the "after red" rule alone. Both were bundled with other changes.

## Q3. Reproduction-first: what does the literature measure?

### Takeaway
Reproduction is the most valuable single signal when it is correct. Oracle repro tests give the largest gain of any hint, and Agentless gains +5 pp from repro-based selection with GPT-4o. But small and mid models rarely write a valid reproduction (14-31% fail-to-pass rates), and a lax repro adds nothing. The standard agent templates ask for a repro script in one line. Declaratively, the safe form is a cheap, time-boxed repro in /tmp that may be skipped.

### Cited Findings
- **Agentless ablation** (GPT-4o, SWE-bench Lite, 300 tasks): majority voting only 25.67% (77) → + regression tests 27.00% (81) → + reproduction tests 32.00% (96), at $0.25 extra per task.
  - It samples 40 repro tests per issue, keeps those that print "Issue reproduced" on the original repo, normalises them and takes the most frequent.
  - 213/300 issues produced such a test.
  - Using only the greedy sample gave 90 resolved.

  — [Agentless, arXiv 2407.01489](https://arxiv.org/html/2407.01489v2)
- **SWE-agent default template**, verbatim steps: "Create a script to reproduce the error and execute it with `python <filename.py>` using the bash tool, to confirm the error" … "Rerun your reproduce script and confirm that the error is fixed!" … "Think about edgecases and make sure your fix handles them as well" — [SWE-agent config/default.yaml](https://github.com/SWE-agent/SWE-agent/blob/main/config/default.yaml)
- **mini-swe-agent SWE-bench template**, verbatim: "1. Analyze the codebase by finding and reading relevant files 2. Create a script to reproduce the issue 3. Edit the source code to resolve the issue 4. Verify your fix works by running your script again 5. Test edge cases to ensure your fix is robust" — [mini-swe-agent swebench.yaml](https://github.com/SWE-agent/mini-swe-agent/blob/main/src/minisweagent/config/benchmarks/swebench.yaml)
- **ORACLE-SWE** (SWE-agent, GPT-5 / GPT-4o / Claude 4.5; no small open models):
  - The order of oracle signals is "Reproduction Test >> Execution Context ∼ Edit Location >> API Usage >> Regression Test". The paper's own section 5.1 orders Verified slightly differently.
  - When GPT-5 extracts each signal for a GPT-4o solver, the gains are: reproduction +26%, execution context (stack traces) +14%, edit location +12%, API usage +8%, regression tests +4%.
  - With all five oracle signals, every pair reached ≥97%.

  — [ORACLE-SWE, arXiv 2604.07789](https://arxiv.org/html/2604.07789v1)
- **Otter** (TDD-Bench-Verified), fail-to-pass rate of generated repro tests:
  - zero-shot: GPT-4o 18.7%, Mistral-large-123B 12.7%;
  - Otter: 31.4% / 26.9%;
  - Otter++ with 5 tests: 37.0% / 32.1%.

  Key tricks: localise the test file, give the model the test file's imports and structure, and fix name errors with flake8. Using Otter++ tests to filter patches raised precision to 65-92% at 30-41% recall — [Otter, arXiv 2502.05368](https://arxiv.org/html/2502.05368v1)
- **Small-model repro rate:** Qwen2.5-Coder-32B produced a valid issue-reproducing test for about 14% of SWT-bench Verified. CoHarden found a lax repro (fails before, passes after, but also passes wrong fixes) added 0.0 pp, while a rigorous one added +8.5 pp — cited in [Fix quality report](../../reports/Fix%20quality%20for%20small%20coding%20models.md) ([SWE-Tester 2601.13713](https://arxiv.org/pdf/2601.13713), [CoHarden 2607.19843](https://arxiv.org/html/2607.19843v1))
- **Correlational evidence:** across 19 agents, validation share correlates with resolution (ρ=+0.50). Strong agents spend 35-37% of steps validating, weak ones 12-19%. But one 78.5% agent validates in about 0.1% of steps, and the "has repro code in the issue" feature was more common in never-solved tasks. These are agent-level correlations on frontier and mid models (incl. 32B Qwen at 38.1%), not causal — [Behavioral drivers, arXiv 2604.02547](https://arxiv.org/html/2604.02547v1)

### Inferences
- Agentless's +5 pp needs 40 samples and voting. A single sequential agent gets the one-shot version, the regime where small models write valid repros about 14-31% of the time. Our own data agrees: E4B 3/21 FAILS_AS_EXPECTED (v5), and the 31B probe showed the bug in 3/14.
- The cheap part that transfers is running code the issue already gives (ORACLE "execution context"/stack traces, v7) and giving the test the right imports (Otter). Inventing a test is the expensive part.
- A repro must be time-boxed (≤2 calls), with an explicit "if it does not fail, say so and move on". Otherwise it eats the 8 minutes.

### Gaps
- No published ablation of "reproduce first" in a single-trajectory agent at 7-32B was found. The SWE-agent and mini-swe-agent templates carry the instruction without an isolated ablation.

## Q4. Verification signals: exit codes, output summaries, targeted tests, pass-to-pass

### Takeaway
Pipelines that select patches run a pruned set of existing tests that passed before the fix (Agentless; SWT-bench's "no newly failing test"). This regression signal is cheap but small (+1.33 pp for Agentless). It matters here because the scorer checks PASS_TO_PASS. Output handling has measured cost effects: masking or truncating old observations halves cost at no loss. A short, explicit tail or grep of test output fits the 5,000-char cap. Frontier agents still close on inadequate evidence 24-40% of the time, and a static reminder fixed about a third of that.

### Cited Findings
- **Agentless regression selection:** run all existing tests, keep those passing on the original code, ask the LLM to drop tests the fix should change, and prefer patches with the fewest regression failures. It deliberately does not use SWE-bench's P2P list ("would inflate performance to 98%"). Effect: 25.67% → 27.00% — [Agentless](https://arxiv.org/html/2407.01489v2)
- **SWT-bench success criterion:** at least one fail-to-pass test and no newly failing test — summarised in [verification_and_test_time_scaling.md](../Coding%20agents%20for%20small%20models/verification_and_test_time_scaling.md) ([Otter/SWT-bench](https://arxiv.org/html/2502.05368v1))
- **Plausible patches are often wrong** (PatchDiff, SWE-bench Verified, 3 tools):
  - 29.6% of plausible patches behave differently from gold, and 28.6% of those are certainly incorrect;
  - 7.8% of all patches pass SWE-bench's tests but fail the developer suite;
  - 27.3% of divergences come from patches that change more behaviour than gold;
  - the inflation is 6.2 pp.

  — [Are "Solved Issues" in SWE-bench Really Solved Correctly?, arXiv 2503.15223](https://arxiv.org/abs/2503.15223)
- **Observation masking** (keeping only recent tool outputs) halves cost against the raw agent and matches or slightly beats LLM summarisation in SWE-agent on Verified — [The Complexity Trap, arXiv 2508.21433](https://arxiv.org/abs/2508.21433). The masking window and model sizes were not in the abstract.
- **Evidence-inadequate closure** (submitting after only non-discriminating passing checks) occurred in 23.8% / 40.5% of baseline rollouts for two strong models. A static reminder about evidence quality gave about a third of the improvement. Separately, Gemini 3 Flash submitted without running any test on 18% of runs (search snippet only) — cited in [verification_and_test_time_scaling.md](../Coding%20agents%20for%20small%20models/verification_and_test_time_scaling.md) ([2607.28871](https://www.alphaxiv.org/abs/2607.28871.md), [2607.07946](https://arxiv.org/pdf/2607.07946))
- **Self-critique without external feedback** is neutral to harmful (Huang et al.) — [arXiv 2310.01798](https://arxiv.org/abs/2310.01798), as reviewed in the [Fix quality report](../../reports/Fix%20quality%20for%20small%20coding%20models.md)
- **Harness:** pytest output beyond 5,000 chars is cut, and `run_command` returns the real exit code when not piped — `data/HARNESS_README.md` §6.1

### Inferences
- The scorer's PASS_TO_PASS check makes "do not break the nearest existing test file" the one verification rule aligned directly with the metric. v2's E4B result (12-63 broken tests → 1) is exactly that.
- The cleanest declarative version that separates pre-existing failures from regressions is the Agentless move done once: run the nearest test file before the edit and after it, and compare FAILED lines. It costs 1 extra call. The `git stash` variant is the same thing after the edit, at 2 calls.
- Output should be summarised by the command, not by the model: `grep -E "^(FAILED|ERROR)" | head`, the last 5 lines, and the exit code. That fits the cap and keeps context small (masking evidence).

### Gaps
- No study measures `-q --tb=short | tail` against full output for agents. The support is indirect (masking, the harness cap).
- No small-model data on how often agents break P2P tests was found (also noted as a gap in the earlier notes).

## Q5. Edit formats for small models

### Takeaway
Exact-match search/replace is the default across SWE agents, and its failure mode is string mismatch. Whole-file is the most format-robust for small models in Aider, but risky for large files and pass-to-pass. Our harness `edit_file` already does whitespace-flexible and regex matching. Our own measured failure is argument parsing (a long string swallows the next parameter), which the R2 heredoc template fixed (malformed 0.62→0.12 per task). A syntax or lint guard after edits is worth about +3 pp in SWE-agent (GPT-4 Turbo).

### Cited Findings
- **Aider code-editing leaderboard:**
  - Qwen2.5-Coder-32B: whole 72.9% (100% correct format, ollama) vs diff 71.4% (94.7% format).
  - Qwen2.5-Coder 14B/7B/3B use whole: 69.2/57.9/39.1%.
  - gemma2:27b q8 with whole: 36.1%.
  - Same model, two formats: gemini-exp-1206 whole 80.5% vs diff 69.2% (format 84.2%); llama-3.1-405b 66.2% vs 63.9% (format 92.5%).
  - Aider defaults lesser-known models to whole.

  — [Aider edit leaderboard](https://aider.chat/docs/leaderboards/edit.html)
- **Agentless** uses Aider-style Search/Replace edits; normalisation uses `ast` — [Agentless](https://arxiv.org/html/2407.01489v2)
- **SWE-Edit:** find-replace "requires exact string matching; a single whitespace mismatch causes the edit to fail".
  - str_replace baseline edit success 93.4% (GPT-5); Kimi K2 75.6%, GLM-4.7 79.6%, MiniMax 82.0%. A dedicated editor raised these to 94-96%, with +1.6 to +4.1 pp resolved.
  - A Qwen3-8B editor: edit success 68.6% → 81.1% after GRPO, resolved 68.5% → 69.9%.
  - Adaptive find-replace/whole-file beat fixed find-replace slightly (81.1% vs 80.2% edit success).

  — [SWE-Edit, arXiv 2604.26102](https://arxiv.org/html/2604.26102)
- **SWE-agent ablation** (GPT-4 Turbo, Lite): edit with linting 18.0%, without linting 15.0%, no edit command 10.3%. The linter rejects syntactically invalid edits and returns the error — cited in [tools_prompts_pitfalls.md](../Coding%20agents%20for%20small%20models/tools_prompts_pitfalls.md) ([SWE-agent, arXiv 2405.15793](https://arxiv.org/abs/2405.15793))
- **Own evidence:**
  - 38% of 31B `edit_file` calls were malformed;
  - R2 heredoc `python - <<'EOF' … assert s.count(old) == 1 … EOF` gave malformed 0.62→0.12, content errors 2.0→0.12, 0 edit failures;
  - v8 never syntax-checks (0/8 tasks), v4c did in 10/24 (trace count, this note).

  — [submissions_tracker.md, v8 ladder](../../../submissions_tracker.md)

### Inferences
- For our stack the edit-format question is mostly about call encoding, not diff syntax. Keep R2's heredoc replace (its assert is our "linter for the match") and add a one-line syntax check. Do not move to whole-file writes: P2P risk on big files, and `write_file` failed 97/99 times.
- Prefer `python -c "import ast,sys; ast.parse(open(sys.argv[1]).read())" path` over `py_compile`. `py_compile` writes `__pycache__/*.pyc` into `/workspace`. That is harmless only if the repo ignores `__pycache__`, and untracked files enter the patch (`git add -N .`). Most repos do ignore it; this is an inference, not checked per task.

### Gaps
- There are no edit-format numbers for Gemma 4 or for w4a16 quantisation. The Aider data are single-file exercises, not repo patches.

## Q6. Self-check before submit, localisation hints, and (briefly) patch voting

### Takeaway
The reference agents' pre-submit review is mechanical, not reflective. SWE-agent shows the diff and asks the agent to remove repro scripts and revert test edits; mini-swe-agent builds the patch from an explicit list of source files only. That matches our two worst v8 mechanics: scratch files in the patch, and repeat submits. Localisation hints with measured value are execution context (stack traces) and exact identifiers or error strings. Patch voting needs K≥8 rollouts and does not fit.

### Cited Findings
- **SWE-agent `review_on_submit_m`**, verbatim: "If you made any changes to your code after running the reproduction script, please run the reproduction script again." "Remove your reproduction script (if you haven't done so already)." "If you have modified any TEST files, please revert them …" "Run the submit command again to confirm." It is shown together with `{{diff}}` — [SWE-agent default.yaml](https://github.com/SWE-agent/SWE-agent/blob/main/config/default.yaml)
- **mini-swe-agent:** "Run `git diff -- path/to/file1 path/to/file2 > patch.txt` listing only the source files you modified". DO NOT MODIFY "Tests, configuration files" and "helper scripts, tests, or tools that you created". "Creating/viewing the patch and submitting it MUST be separate commands" — [mini-swe-agent swebench.yaml](https://github.com/SWE-agent/mini-swe-agent/blob/main/src/minisweagent/config/benchmarks/swebench.yaml)
- **Our harness:** `submit_patch` stages untracked files (`git add -N .`) and returns `patch_size` and `files_changed`. It does not count against the call budget, and the session ends after the turn finishes — `data/HARNESS_README.md` §6.1. Our v8r1/v8r2 runs had 3.12/4.38 repeat submits per task driven by scratch files in /workspace — [submissions_tracker.md](../../../submissions_tracker.md)
- **Localisation:**
  - ORACLE-SWE execution context (stack traces) +14% and edit location +12% for GPT-4o when extracted by GPT-5 — [ORACLE-SWE](https://arxiv.org/html/2604.07789v1)
  - Agentless file-level localisation 69.7% on Lite, function 52.0%, line 35.3% — [Agentless](https://arxiv.org/html/2407.01489v2)
  - The gold write-ups find that localisation is good enough and repair and scope are what fail — [Gold medal writeups report](../../reports/Gold%20medal%20Gemma%20agent%20writeups.md)
- **Patch voting / selection:** Agentless majority voting over normalised patches (25.67% alone). R2E-Gym and DeepSWE gains need best-of-16 to 26 — [Fix quality report](../../reports/Fix%20quality%20for%20small%20coding%20models.md). Our v6 (2 parallel fixers + selector) was submitted untested at 31B, and its score is not recorded in the tracker.

### Inferences
- Pre-submit review should be a command, not a question: `git status --short` and `git diff --stat`, then delete untracked non-source files. "Is this correct?" from a small model mostly returns yes (Q4 self-critique evidence).
- Localisation hints are already in v8 (grep the most specific identifier or error string). The missing piece is the stack-trace rule: when the issue or a run shows a traceback, open the innermost frame under `/workspace` first. v7 showed this works mechanically when the code runs.

### Gaps
- No measurement exists of whether a diff-review step reduces wrong-file edits for small models.

## Q7. Candidate prompt rules to test (one per ladder rung or variant)

### Takeaway
The best-supported, cheapest candidates do not resurrect v2 verbatim. They are three things:
- (a) one combined verify command (syntax check + nearest test file + exit code + FAILED lines), written as a copyable template inside step 3;
- (b) a soft rule that separates "could not run" from "my change broke it", with a single before/after comparison;
- (c) a mechanical pre-submit cleanup plus submit-once.

Each costs 1-2 calls (about 20-60 s at 31B), and their target measures are already computed by `analyze_run --ladder`.

### Cited Findings
- Evidence for each rule is cited in Q1-Q6 above. The cost figures use our measured 31B pace: v8 averaged 316 s for 29.9 calls, about 10.6 s per call including tool time — [submissions_tracker.md, ladder s1 table](../../../submissions_tracker.md)

### Inferences
Candidate rules. Wording sketches are meant to replace or extend v8 step 3/4 lines, not to be added as new bullets elsewhere.

1. **V1, one-call verify template (v2 brought back, tightened).**
   - Wording: "After your edit run, as one command: `python -c \"import ast,sys;[ast.parse(open(f).read()) for f in sys.argv[1:]]\" <edited files> && python -m pytest <nearest test file> -q > /tmp/out.txt 2>&1; echo \"PYTEST_EXIT=$?\"; grep -E '^(FAILED|ERROR)' /tmp/out.txt | head -15; tail -n 5 /tmp/out.txt`. Only PYTEST_EXIT=0 means passed. Find the test file with `git grep -l <edited function or module> -- 'tests/*.py' | head -5`."
   - Evidence: v1→v2 E4B regressions 12-63 → 1; scorer checks P2P; SWE-agent lint +3 pp; v8 tested before submit in 1/8.
   - Cost: 1 call plus test time (5-60 s).
   - Moves: tasks never tested (v8 7/8), `PYTEST_EXIT` marker seen, tasks ending with SyntaxError in grading, P2P failures in the re-grade.
   - Risk: a slow test file eats the 240 s timeout. Mitigation: "if it runs over 60 s, add `-k <name>`". Without `-x` the run is full-file, so this is the reason to cap.
2. **V2, read the exit code correctly (soft red rule).**
   - Wording: "PYTEST_EXIT=1: read the FAILED lines; if a failing test checks the code you changed, fix your change once. PYTEST_EXIT=2/4/5, or errors like ModuleNotFoundError for a third-party package or a missing fixture: the test could not run, which is not caused by you; do not try to repair it; move on."
   - Evidence: red-final tasks were mostly resolved (3/4, 3/4, 3/3, 2/3), so most reds are environment; v4c skill already had the 2/4/5 meanings; v8's "ignore pre-existing" intent kept.
   - Cost: 0-2 calls (one fix plus a re-run).
   - Moves: edited after a red marker (0-2 per run now), re-runs without an edit, wasted-call share.
   - Risk: the model labels a real regression as "environment". Keep the rule to one fix round (repair loops saturate fast; CoHarden).
3. **V3, before/after baseline on the nearest test file (Agentless regression, done once).**
   - Wording: "Before your first edit, run the template's pytest part once with output to /tmp/before.txt. After the edit, a test that is FAILED now but was not FAILED in /tmp/before.txt is broken by you; fix it unless the task changes that behaviour."
   - Evidence: Agentless +1.33 pp from regression tests; K Prize P2P baseline; v2's unused `git stash` advice. This replaces it at 1 call instead of 2.
   - Cost: +1 call, +test time, before the edit. That delays the first edit, which hurts under v8's "edit by call 12" pacing.
   - Moves: new P2P failures in the re-grade, first successful edit call.
   - Risk: time; interacts with V1. Test only after V1, as a separate rung.
4. **V4, pre-submit cleanup.**
   - Wording: "Before submit_patch, run `git status --short`. Delete every file you created that is not a source file the task needs (`rm`); revert any test or config file you touched (`git checkout -- <file>`). Scratch scripts only ever go to /tmp."
   - Evidence: SWE-agent review_on_submit, mini-swe-agent source-only patch; v8r1 scratch loop (up to 25 submits); core-dump patch (backlog).
   - Cost: 1 call (cleanup sometimes +1).
   - Moves: repeat submits per task (v8r1 3.12, v8r2 4.38), `files_changed` vs reference, extra files.
   - Risk: low. The model could delete a needed new file: the task asks for new docs_src files in fastapi_15280/14978.
5. **V5, submit once.**
   - Wording: "Call submit_patch once. When it returns patch_size > 0, reply with the single word Done and no tool call. Never call submit_patch again."
   - Evidence: the harness ends the session after a text-only reply post-submit; repeat submits v4b 3.67, v4c 2.96 per task.
   - Cost: saves calls and time.
   - Moves: repeat submits, seconds after submit.
   - Risk: none measured. It is already in the tracker's "fix before session 2" list.
6. **V6, soft, time-boxed reproduction in /tmp.**
   - Wording: "If the issue shows code, an error or a traceback, copy it into /tmp/repro.py with one heredoc and run it before editing (at most 2 calls). If it does not show the bug, say so in one line and continue. Re-run it after the edit."
   - Evidence: Agentless +5 pp (with 40 samples); ORACLE-SWE repro and execution context the top signals; v7 fired 8/14 and showed the bug 3/14; small models write valid repros about 14-31% of the time.
   - Cost: 2-3 calls, about 30-60 s.
   - Moves: tasks with a /tmp check (v8 about 0), `fix_incomplete` labels, first-edit call (will rise).
   - Risk: medium. Time, and only about 3/14 public tasks have reacting examples. Needs V4/V5 beside it (scratch-file loop). This is the ladder's R5 slot.
7. **V7, stack-trace localisation.**
   - Wording: "If a traceback appears (in the issue or in your run), open the innermost frame inside /workspace first, with read_file around that line."
   - Evidence: ORACLE-SWE execution context +14% (GPT-4o); v7 traceback frames located the right function.
   - Cost: 0 (it replaces a search).
   - Moves: calls before first edit.
   - Risk: low. Tracebacks in wheels or site-packages point outside the repo, so keep "inside /workspace".
8. **V8, evidence line before submit (anti false-closure).**
   - Wording: "Before submit_patch, write one line: the command you ran after your last edit and its PYTEST_EXIT or output line. If there is none, run the verify template first."
   - Evidence: evidence-inadequate closure 24-40% and a static reminder fixed about 1/3 (frontier); self-critique without evidence does not help, so this is tied to an executed command.
   - Cost: 0-1 call.
   - Moves: tasks never tested, the `verify_irrelevant_tests` judge label.
   - Risk: low. It may be ignored, like v3a's required step, unless it sits inside step 4's numbered list.
9. **Keep R2's heredoc edit** with its `assert s.count(old) == 1`, plus the "never retry an unchanged failed call" rule.
   - Evidence: malformed 0.62→0.12; SWE-Edit's mismatch is the main str_replace failure.
   - Cost: 0.
   - Moves: malformed calls, content errors.
   - Risk: the scratch-file loop. Ship it only with V4/V5.
10. **Do not adopt** these:
    - a hard "never submit while tests fail" gate (the red signal is mostly environment);
    - reflective "review your patch, is it correct?" steps (Huang; reviewer precision about 50%);
    - multi-candidate voting (K≥8 needed; v6 unmeasured);
    - whole-file `write_file` edits (97/99 failures; P2P risk).

Suggested order on the ladder:
1. V5 + V4: mechanics; they unblock R2.
2. V1: the v2 revival, the main question.
3. V2.
4. V3 only if V1 shows P2P regressions in the re-grade.
5. V6/V7 in the R5 slot.

Judge each rung by its target measure (solves within ±1 = noise on probe8). Keep the bench mean at or below about 250 s per task.

### Gaps
- Per-rule cost in seconds at 31B is estimated from the mean pace (about 10.6 s per call), not measured. Test-file runtimes vary per repo and are unknown for the hidden repos.
- Whether hidden-repo tasks have runnable nearest test files is unknown. On public fastapi/requests tasks several test files need fixtures not present (httpbin), which is the main source of false reds.
