# Verification and Test-Time Scaling for SWE-bench-Style Bug-Fixing Agents (small models, tight budgets)

Context for the reader: the target is a declarative Google ADK agent on 4-bit Gemma 4 (31B or E4B), offline, about 6 min and about 28 tool calls per task, tools run_command/read_file/edit_file/write_file/submit_patch/get_status, with the grading tests hidden. Most published test-time scaling (TTS) results use 16 to 40 samples plus trained verifiers. That is far beyond this budget, so the feasibility notes matter more than the headline numbers.

## Q1. How much do reproduction scripts and running existing tests improve resolve rates?

### Takeaway
Reproduction tests are the strongest single verification signal in the literature. In Agentless (GPT-4o, SWE-bench Lite), adding them to patch selection raised resolution from 27.0% to 32.0%, while regression tests alone added only +1.3 pts. Generated tests are noisy, though: often under 20% of them discriminate the bug, and up to 10% are actively misleading. Inside a single trajectory, prompting the agent to validate more improves evidence quality but has not been shown to move resolve rate.

### Cited Findings
- Agentless (Jul 2024; GPT-4o; SWE-bench Lite, 300 issues) ablates patch selection over 40 candidates:
  - Majority voting only: 77 (25.67%).
  - Plus regression tests: 81 (27.00%), extra cost $0.01/issue.
  - Plus reproduction tests: 96 (32.00%), extra cost $0.25/issue.
  - Total cost: $0.70/issue on average. — [Agentless arXiv 2407.01489](https://arxiv.org/html/2407.01489v2)
- How Agentless builds and uses reproduction tests — [Agentless](https://arxiv.org/html/2407.01489v2)
  - It samples 40 tests per issue (1 greedy + 39 at T=0.8). Each must print "Issue reproduced", "Issue resolved" or "Other issues".
  - Tests that do not print "Issue reproduced" on the original repo are discarded. The most frequent normalized test is then kept.
  - Only 213 of 300 issues got a reproducing test. Only 94 of those printed "Issue resolved" with the gold patch, so a reproduction test is often missing or wrong.
  - With 1 greedy test instead of 40: 90 fixes, vs 96 at 40 tests.
- Agentless patch selection order — [Agentless](https://arxiv.org/html/2407.01489v2)
  1. Run the regression tests, after the LLM removes tests the fix may legitimately change.
  2. Keep the patches with the fewest failures.
  3. Keep the patches whose reproduction test prints "Issue resolved", falling back to the step-2 set if none do.
  4. Majority vote over AST-normalized patches.
- TestPrune (Oct 2025) adds minimized regression tests (about 9 to 11 per instance, chosen from suites of about 9k to 12k) plus Otter reproduction tests to Agentless selection — [arXiv 2510.18270](https://arxiv.org/html/2510.18270v1)
  - Resolution gain: +9.4% to +12.9% relative, of which regression tests alone give +2.4% to +4.1% relative.
  - SWE-bench Verified with Claude-3.7: 50.8% to 55.6%. With GPT-4o: 38.8% to 43.8%.
  - Runtime: full suites average 23m49s per instance, the minimized set 52s (27x less).
- Otter (Feb 2025) — [Otter arXiv 2502.05368](https://arxiv.org/html/2502.05368v1)
  - It generates a fail-to-pass test from the issue in 31.4% of cases, and 37.0% with a 5-run ensemble (Otter++).
  - Used as a filter on leaderboard systems, these tests raise patch precision to 65% to 92%, at a recall of 30% to 41%. For the #3 system, precision went from 60.8% to 91.9% at 33% recall.
- SWT-bench (2024): generated tests used as a filter roughly doubled SWE-Agent patch precision. A prior result is 47.8% precision at 20% recall on SWE-Agent. — [SWT-bench / Otter discussion](https://arxiv.org/html/2502.05368v1); [SWT-bench](https://alphaxiv.org/abs/2406.12952)
- R2E-Gym (Apr 2025), execution-based verifier — [R2E-Gym arXiv 2504.07164](https://arxiv.org/html/2504.07164)
  - Its trained testing agent writes about 10 tests per run.
  - For most problems, under 20% of the generated tests give a discriminative signal. Up to 10% of a problem's tests are "toxic": they pass wrong patches and fail correct ones.
  - Regression tests alone as the selector: 47.4% Best@26, vs 51.0% for the hybrid.
- Anthropic's Claude 3.5 Sonnet SWE-bench Verified agent (49%) prompts this workflow — [Anthropic engineering blog](https://www.anthropic.com/news/swe-bench-sonnet)
  - Explore the repo, write a reproduce script, edit, rerun the script, consider edge cases.
  - It uses only a bash tool and an edit tool, with minimal scaffolding.
- Validation-evidence study (Jul 2026; gpt-5.6 models; 110 tasks from SWE-bench Verified and SWE-rebench) — [arXiv 2607.28871](https://www.alphaxiv.org/abs/2607.28871.md)
  - 46.0% of passing validation events in agent trajectories carried no bug-discriminating information: they were regression-only or misleading.
  - 26.9% of the checks that "fail on buggy code and pass on the candidate" also failed on the gold fix.
  - A bug-contrast feedback intervention cut evidence-inadequate closure by 7.8 pts, but resolution barely moved: 65.9%, 66.0% and 66.8% across the three arms.
- An abstract surfaced in search reports the contribution order of SWE-bench signals as "Reproduction Test >> Execution Context ~ Edit Location >> API Usage >> Regression Test". I did not verify the paper itself. — [search result arXiv 2601.20789 / 2604.00362, unverified](https://arxiv.org/pdf/2601.20789)

### Inferences
- In multi-sample pipelines, reproduction tests matter mainly as a **selector** among many candidates. With one trajectory, a repro script is mostly a localization and debugging aid. Its effect on resolve rate is not cleanly measured.
- Regression tests are cheap insurance (+1 to +4% relative) but weak alone. Running the whole suite is infeasible: about 24 min/instance on SWE-bench. For a 6-min budget, the agent should run only the targeted test file or module nearest the edited code.
- A repro script from a small model is often wrong. Agentless got a valid repro for only 71% of issues, and only 31% (94/300) behaved correctly with the gold patch. Treat "my repro now passes" as weak evidence, not proof.

### Gaps
- I found no clean single-trajectory ablation for SWE-agent or OpenHands ("with vs without reproduce step", same model) with resolve-rate numbers.
- I found no reproduction-test ablation for 7B to 32B open models specifically.

## Q2. Test-time scaling results: gains per extra sample, especially for 7B to 32B models

### Takeaway
Best-of-k with a good selector gives large gains, but these come from k=5 to 40 and from trained verifiers:
- 32B open models: about +10 to +17 pts (SWE-Gym 20.6 to 32.0 at k=16; R2E-Gym 34.4 to 51.0 at k=26; DeepSWE 42.2 to 59 at k=16).
- Frontier agents: about +6 pts at k=5 (OpenHands critic 60.6 to 66.4).

Gains are roughly log-linear in k, so the first extra sample is the most valuable. There is always a large gap between pass@k (oracle) and what any selector achieves.

### Cited Findings
- **SWE-Gym** (Dec 2024; Qwen2.5-Coder-32B agent plus a 32B outcome reward model (ORM) verifier on trajectories) — [SWE-Gym arXiv 2412.21139](https://arxiv.org/pdf/2412.21139); numbers via [emergentmind summary](https://www.emergentmind.com/topics/swe-gym), not cross-checked against the paper table
  - OpenHands agent: Verified 20.6% to 32.0% and Lite 15.3% to 26.0% with best-of-16.
  - The paper reports that Best@k is "strongly linear on a log scale", with a persistent pass@k vs best@k gap from verifier imperfection.
- **R2E-Gym** (Apr 2025; R2E-Gym-32B; SWE-bench Verified) — [R2E-Gym](https://arxiv.org/html/2504.07164); [project page](https://r2e-gym.github.io)
  - Pass@1 is 34.4%. Pass@26 (oracle) is 64.4%.
  - Best@26 is 51.0% with the hybrid verifier and 49.4% at Best@16.
  - Single verifiers plateau: execution-based 43.7%, execution-free 42.8%.
  - Sampling: 1 trajectory at T=0 plus 25 at T=0.8/0.9.
  - The execution-free verifier (a 14B LoRA YES/NO judge) drops from 42.8% to 37.6% if it sees only the patch without the trajectory. It relies heavily on the agent's "thoughts", which is a self-reported-success bias.
  - SFT pass@1 by size: 7B 19.0%, 14B 26.8%, 32B 34.4% (Verified).
  - Going from 16 to 21 edit rollouts adds +0.8 pts. Adding 5 cheaper test-agent rollouts instead gives about +1.7 pts.
- **DeepSWE-Preview** (Agentica/Together, Jul 2025; Qwen3-32B, RL only) — [DeepSWE blog summary](https://joshuaberkowitz.us/blog/news-1/deepswe-preview-sets-a-new-standard-for-open-source-coding-agents-with-reinforcement-learning-491); [Notion write-up](https://pretty-radio-b75.notion.site/DeepSWE-Training-a-Fully-Open-sourced-State-of-the-Art[…]-by-Scaling-RL-22281902c1468193aabbe9a8c59bbe33)
  - Pass@1 is 42.2% (average of 16 runs). Pass@16 is 71%.
  - With hybrid TTS (execution-based plus execution-free verifiers) it reaches 59% Best@16.
  - The blog calls the 59% "Pass@1", but it is best-of-16 selection.
- **CodeMonkeys** (Jan 2025; Claude 3.5 Sonnet; SWE-bench Verified) — [Stanford blog](https://scalingintelligence.stanford.edu/blogs/codemonkeys); [arXiv 2501.14723](https://arxiv.org/html/2501.14723v1)
  - It samples many (edit, test) pairs. "Serial" scaling means more iterations per state machine; "parallel" means more independent machines.
  - Oracle coverage is 69.8% and random selection 45.8%. Final selection reaches 57.4%, closing about half the gap.
  - Total cost was about $2,300 for the full benchmark.
- **OpenHands critic** — [OpenHands blog Apr 2025](https://openhands.dev/blog/sota-on-swe-bench-verified-with-inference-time-scaling-and-critic-model); [OpenHands blog Mar 2026](https://openhands.dev/blog/20260305-learning-to-verify-ai-generated-code); [Critic Rubrics arXiv 2603.03800](https://arxiv.org/pdf/2603.03800)
  - Apr 2025: a Qwen2.5-Coder-32B critic trained with temporal-difference learning (reward 1 if all unit tests pass, gamma 0.99) took the agent from 60.6% (1 rollout) to 66.4% (best of 5), on a log-linear trend.
  - The authors found a dedicated trained critic beat prompting an LLM to rerank. They give no numbers for that comparison.
  - 2026 update, on the subset of SWE-bench Verified tasks with mixed outcomes: critic Best@8 is 73.8% vs 57.9% for random choice.
  - Early stopping beat random by +17.7 pts using about 1.35 attempts on average.
  - The 2026 critic is a 4B model trained with rubric supervision, worth up to +15.9 pts.
- **Kimi-Dev** (Sep 2025, ICLR 2026; 72B, Agentless-style workflow) — [Kimi-Dev arXiv 2509.23045](https://arxiv.org/html/2509.23045v1); scaling numbers from [review summary](https://liner.com/review/kimidev-agentless-training-as-skill-prior-for-sweagents)
  - Test-time self-play between a BugFixer and a TestWriter: going from 1x1 to 40x40 patch-test pairs raised SWE-bench Verified from 48.0% to 60.4%.
  - Agentic pass@1 after SFT on 5k trajectories is 48.6%.
- **SWE-Search** (Oct 2024, ICLR 2025): Monte Carlo tree search (MCTS) plus an LLM value agent with qualitative feedback, built on moatless-tools. It reports a 23% relative improvement across 5 models on SWE-bench Lite, from the authors' own reporting. — [ICLR 2025](https://proceedings.iclr.cc/paper_files/paper/2025/hash/a1e6783e4d739196cad3336f12d402bf-Abstract-Conference.html)
- **"Thinking Longer, Not Larger" / SWE-Reasoner** (Mar 2025, Alibaba Tongyi; 32B): reward-model plus execution-guided search and a DPO-trained ORM for final ranking — [arXiv 2503.23803](https://arxiv.org/html/2503.23803v2)
  - v1 reports 37.6% on Verified. v2 and ASE 2025 report 46%.
  - The discrepancy is unexplained in what I read.
- **Agentless sampling curve:** one greedy sample per location set gives 80 fixes, and performance plateaus near 40 samples. The oracle upper bound over 40 samples is 42.0%, vs 32.0% achieved. — [Agentless](https://arxiv.org/html/2407.01489v2)

### Inferences
- With log-linear scaling, going from k=1 to k=2 is the cheapest step on the curve. But nearly all published gains rely on a **trained** verifier, an execution-based selector with many generated tests, or k of 5 or more. With k=2 and a prompt-only Gemma judge, expect much less than the reported +6 to +17 pts. The gain may be small or zero.
- Execution-free judges are biased toward trajectories whose reasoning *sounds* successful (the R2E-Gym attention finding). A same-model self-judge will likely favour confident, wrong trajectories.
- The best low-k selector in the literature is execution-based: regression tests plus a reproduction test, then majority vote. It needs patch candidates that can be run against the same test, which a single ADK agent can approximate only within one sandbox.

### Gaps
- I found no published Best@2 or Best@3 numbers for 7B to 32B SWE agents. R2E-Gym does not report k=2/4/8 in the text I read.
- I found no TTS results for Gemma-family models or 4-bit quantized models.
- I did not fetch exact per-k Pass@k curves for SWE-Gym or DeepSWE; they are in the papers' figures.

## Q3. What is achievable within about 6 minutes and about 28 tool calls per task, for one ADK agent with sub-agents sharing one model?

### Takeaway
Published TTS budgets are an order of magnitude larger than this one:
- R2E-Gym: 26 rollouts of up to 40 steps each.
- Agentless: 40 patches plus 40 tests.
- CodeMonkeys: about $2,300 for the full benchmark.

A full second independent attempt in 28 calls is unlikely to fit. The plausible options are:
- one trajectory with a cheap repro-run-edit-rerun loop plus a targeted regression run;
- optionally, a short reviewer step that checks the diff against the issue and the test output, and can veto or repair before `submit_patch`.

### Cited Findings
- Per-trajectory budgets in training and eval setups:
  - R2E-Gym testing-agent trajectories: 40-step limit and a 5-minute timeout. — [R2E-Gym](https://arxiv.org/html/2504.07164)
  - A Gemma 4 26B-A4B (FP8) run with mini-swe-agent took 38 steps to self-submit a correct patch on one SWE-bench Lite instance (sympy-11400). A Qwen 3.5 35B took 49 steps. Getting there took 28 tries over two days of scaffold debugging. — [ai-muninn blog, Apr 2026](https://ai-muninn.com/en/blog/dgx-spark-gemma4-swe-bench-scaffold-engineering)
  - That blog, a single-instance anecdote, also reports these Gemma 4 scaffold findings:
    - A structured str_replace editor plus a ban on `cat >`/`sed` for source edits was needed. Without it the model rewrote whole files and deleted methods.
    - Reasoning-parser flags produced wrong patches with duplicated methods.
    - Tool-call parsing deadlocks ("No tool calls found") occurred.
    - Non-submission at the finish step (EOFError) counts as failure.
- Early stopping with a critic reached most of the best-of-k gain with about 1.35 attempts on average, so selective retry is much cheaper than fixed best-of-k. — [OpenHands Mar 2026](https://openhands.dev/blog/20260305-learning-to-verify-ai-generated-code)
- Test rollouts are cheaper than edit rollouts per point of Best@K gained (R2E-Gym: 5 test rollouts gave +1.7 pts vs 5 edit rollouts +0.8 pts). — [R2E-Gym](https://arxiv.org/html/2504.07164)
- A plan-execute-verify scaffold cut evidence-inadequate closure from about 23.8% to 8.3% in an exploratory 20-task replication with frontier models. That replication did not report resolve-rate gains. — [arXiv 2607.28871](https://www.alphaxiv.org/abs/2607.28871.md)

### Inferences (feasibility for the Kaggle setup)
- **Budget arithmetic.** About 28 calls in 6 min is about 13 s per call, including model generation on a 4-bit 31B model on L4s. A minimal useful loop looks like this, which leaves little room for a second attempt:
  - about 6 to 10 calls to explore and localize;
  - 1 to 2 to write and run a repro in `/tmp`;
  - 2 to 4 to edit;
  - 2 to 3 to rerun the repro and the targeted tests;
  - 1 to submit.
  - That is about 15 to 20 calls in total.
- **Option A, single trajectory with an embedded verify gate (most feasible).**
  - Reproduce first: a `/tmp` script that must fail before the fix.
  - Edit, then rerun the repro and the nearest existing test file with a visible exit code.
  - Submit only after both pass, or when the budget is near its end.
  - This mirrors the Anthropic and Agentless workflows. It costs about 3 to 5 calls.
- **Option B, Option A plus a reviewer sub-agent (SequentialAgent: fixer then reviewer).**
  - The reviewer gets the diff, issue text and test output, and answers a fixed checklist:
    - does it address the issue as stated?
    - were unrelated code paths changed?
    - did it touch test or config files?
    - did the tests actually run?
  - It costs 1 to 3 calls plus one model context. Expect a modest gain at best: same-model judges are biased (R2E-Gym), and frontier evidence shows validation prompts improve evidence quality but not resolve rate.
- **Option C, two attempts plus selection (ParallelAgent or LoopAgent).**
  - Each attempt would get about 12 to 14 calls, which is below the 38-step anecdote for Gemma 4.
  - Selection would need a shared executable signal, for example both patches run against the same repro.
  - Risk: two half-finished attempts score worse than one complete one. It also needs care with workspace state, since parallel edits in one `/workspace` collide.
  - I would rate this unlikely to pay off unless a single attempt reliably finishes in about 12 calls.
- **Option D, conditional retry (LoopAgent with an exit condition).** Retry only if the verify gate fails, the cheap analogue of critic early stopping. It is the best fit if Option A often ends early.
- Running tests on the hidden test set is impossible, so all selection must rely on agent-generated repros and visible existing tests. These are exactly the noisy signals described above, with under 20% discriminative and up to 10% toxic.

### Gaps
- I found no published study of TTS under a fixed wall-clock budget of a few minutes, or under a call cap like 28.
- I found no data on whether a same-model reviewer helps or hurts small models on SWE tasks.
- I did not research ADK-specific sub-agent overhead (context duplication, extra model calls per transfer).

## Q4. How do agents handle the risk of breaking existing tests, and false "verified" claims?

### Takeaway
Pipelines guard against regressions by running a pruned set of existing tests and keeping the patches with the fewest new failures. They do this after asking the LLM to drop tests the fix should legitimately change. False "verified" claims are common even in frontier agents:
- frontier agents: 18% submit without running any test, and 24% to 40% close on non-discriminating evidence;
- small models: self-checks give non-positive gains, and external small verifiers accept up to 89.5% of wrong answers.

### Cited Findings
- Agentless regression handling has three parts — [Agentless](https://arxiv.org/html/2407.01489v2)
  - It first runs all existing tests to find those that pass on the original code.
  - An LLM then removes tests the fix may intentionally change.
  - Patches with the fewest regression failures are kept.
- TestPrune minimizes regression suites to about 9 to 11 tests per instance via coverage-based selection, at precision 0.63 and coverage recall 0.71. — [arXiv 2510.18270](https://arxiv.org/html/2510.18270v1)
- R2E-Gym gives execution-based scores only to patches with the top regression-test score, so regression tests act as a hard filter before generated-test scoring. — [R2E-Gym](https://arxiv.org/html/2504.07164)
- SWT-bench success criterion: at least one fail-to-pass test and no test that newly fails after the fix. — [Otter/SWT-bench summary](https://arxiv.org/html/2502.05368v1)
- DeepSWE-benchmark (2026): Gemini 3 Flash submits without running any test on 18% of runs. Claude Opus 4.7 and GPT-5.4 write project-framework tests on more than 80% of runs. — [arXiv 2607.07946](https://arxiv.org/pdf/2607.07946) (via search snippet; not fetched in full)
- Evidence-inadequate closure (submitting after only non-discriminating passing checks) — [arXiv 2607.28871](https://www.alphaxiv.org/abs/2607.28871.md)
  - It occurred in 23.8% of baseline rollouts with a strong model and 40.5% with a second model.
  - A simple static reminder to attend to evidence quality gave about a third of the improvement.
- The SIEVE study on small instruction-tuned models covered GSM8K and HumanEval, not SWE tasks. Naive self-check gave non-positive gains for all models, and an external verifier showed up to 89.5% false acceptance on incorrect Gemma answers. — [ICML 2026 SIEVE](https://icml.cc/virtual/2026/77914) (via search snippet; not fetched)
- R2E-Gym's execution-free verifier relies on agent thoughts, a mechanism by which confident-sounding false claims get selected. — [R2E-Gym](https://arxiv.org/html/2504.07164)

### Inferences
- For Gemma at 4 bits, enforce verification **structurally** rather than trusting the model's claim of success:
  - require the actual exit code of the test or repro run to appear in context before `submit_patch`, as already done in this repo's v2;
  - require the repro to have *failed* before the edit, which is Agentless's discard rule;
  - restrict the regression run to the test file(s) nearest the edited module.
- A reviewer prompt should ask for concrete evidence, such as "quote the failing-before / passing-after output". A yes/no "is this correct?" question will mostly return "yes" from a small model.
- The hidden graders include existing tests (pass-to-pass), so unrelated edits and whole-file rewrites are a real regression risk. The structured-edit-tool finding for Gemma 4 suggests limiting edits to small targeted replacements.

### Gaps
- I found no measured rate of false "verified" claims for 7B to 32B open SWE agents specifically.
- I found no published data on how often candidate patches break pass-to-pass tests: TestPrune and Agentless do not quantify it.
- The DeepSWE-benchmark and SIEVE figures come from search snippets and were not verified against full text.
