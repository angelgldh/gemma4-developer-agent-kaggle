# Inference-time verification for fix quality: small models (4B-32B), one attempt, about 5-6 minutes per task

Scope and relation to prior notes:
- This file extends `research_notes/Coding agents for small models/verification_and_test_time_scaling.md`, called "prior notes" below.
- Results already recorded there are only referenced here, not repeated. They are Agentless selection ablations, TestPrune, Otter, R2E-Gym, SWE-Gym, DeepSWE, CodeMonkeys, the OpenHands critic, Kimi-Dev, SWE-Search, and the validation-evidence study arXiv 2607.28871.
- New material here: test strength ("lax" vs "rigorous" repro tests), small-model test generation rates, reviewer accuracy (SpecRover, weak-reviewer audits), the self-correction literature, iterative-repair saturation, plausible-but-incorrect patches, and budget/turn-limit studies.

Budget arithmetic used throughout:
- At 20-40 tokens/s decode for one sequence, 5-6 minutes is roughly 6k-14k generated tokens per task if decode dominates. Prefill of growing contexts and tool execution time (pytest) eat into that further.
- So the budget allows one trajectory with about 3-6 short verification actions. It does not allow a second full trajectory, and it does not allow a k=5-40 sampling pipeline.
- These figures are my arithmetic from the stated throughput, not a measured result.

## Q1. Reproduction tests and fail-to-pass validation of the agent's own test: how much do they help, especially for small models, and how do they fail?

### Takeaway
A reproduction test helps only when it is **rigorous**: it fails on the buggy code, and it would also fail on plausible-but-wrong fixes. A "lax" fail-to-pass test, which only detects the symptom, gave **zero** resolution gain in a controlled study, while a rigorous test gave +8.5 pts (frontier models).

Small open models rarely produce a working fail-to-pass test at all: Qwen2.5-Coder-32B reached about 14% on SWT-bench Verified. For a 31B model, a self-written repro is therefore mainly a localization and debugging aid and a weak acceptance signal, not a reliable gate.

### Cited Findings
- **CoHarden** (Jul 2026), via a controlled BRT-injection study on SWE-bench Verified ∩ SWT-bench Verified (433 instances) — [arXiv 2607.19843 (HTML)](https://arxiv.org/html/2607.19843v1)
  - The repair agent was given a bug reproduction test (BRT).
  - Lax tests gave 69.5% Resolved vs 69.5% with no test, so +0.0. Rigorous tests gave +8.5 pts.
  - Definitions:
    - Lax: the test passes fail-to-pass, but at least 20.2% of synthetic mutation patches pass it while failing the golden test.
    - Rigorous: the test is fail-to-pass and below that laxity cutoff.
- **CoHarden: the wrong-fix-with-passing-test mode** — [arXiv 2607.19843](https://arxiv.org/html/2607.19843v1)
  - In the OpenHands+Cogen baseline, 80 of 166 unresolved instances (48.2%) had a test that passed fail-to-pass, paired with a wrong fix.
  - So the agent's "my repro now passes" was true and the fix was still wrong in about half the failures.
- **CoHarden: mutation operators.** The operators used to probe test laxity are themselves a taxonomy of plausible-wrong fixes — [arXiv 2607.19843](https://arxiv.org/html/2607.19843v1)
  - symptom suppression;
  - incomplete fix;
  - input-specific shortcut;
  - behavior substitution.
- **CoHarden: main results** (frontier and mid-size API models only) — [arXiv 2607.19843](https://arxiv.org/html/2607.19843v1)
  - GPT-5-mini:
    - CoHarden 69.4% Resolved, $0.84/instance.
    - OpenHands + co-generated test 61.4%, $0.56.
    - OpenHands fix-only 58.9%, $0.39.
    - SWE-agent fix-only 59.8%, $0.10.
    - mini-SWE-agent 55.3%.
  - GPT-5.4 76.2%. Claude Opus 4.5 78.7%.
  - Co-generating a test inside the trajectory (OpenHands+Cogen vs OpenHands) gave about +2.5 pts with GPT-5-mini, at about 1.4x cost.
- **SWE-Tester** (Jan 2026), for open-weight models — [arXiv 2601.13713](https://arxiv.org/pdf/2601.13713), from a search snippet whose full table was not read
  - The best open model, Qwen2.5-Coder-32B, reaches a 14.09% success rate generating issue-reproducing tests on SWT-bench Verified (433 instances).
  - SFT adds about +4 pts for that model and up to about +10 pts for others.
  - The metric is labeled "success rate" in the snippet, assumed to be fail-to-pass.
- **SWT-bench leaderboard reference** (Amazon Q Developer Agent, unpublished, frontier) — [SWE-Tester](https://arxiv.org/html/2601.13713) citing the leaderboard
  - Fail-to-pass rate 37.7% on Lite and 49.0% on Verified.
  - Even the best frontier test-writers produce a valid fail-to-pass test for only about half of issues.
- **SpecRover** (Aug 2024; Claude 3.5 Sonnet, T=0) — [arXiv 2408.02232v4](https://arxiv.org/html/2408.02232v4)
  - It generated a reproducer for only 119 of 300 SWE-bench Lite tasks (about 40%).
  - It resolved 31.0% on Lite and 19.31% on full SWE-bench.
  - Average cost $0.65 and 309 s per Lite issue.
- **Agentless reference (in prior notes):** valid reproducing tests for 213 of 300 issues, of which only 94 behaved correctly with the gold patch — [Agentless](https://arxiv.org/html/2407.01489v2)
- **Dynamic cogeneration of BRTs within the repair trajectory** (Google, 120 internal bugs) — [arXiv 2601.19066](https://arxiv.org/pdf/2601.19066), abstract only
  - It produces BRTs for at least as many bugs as a dedicated BRT agent, without reducing the plausible-fix rate.
  - In other words, writing the test inside the same trajectory did not hurt fixing.
  - The abstract gives no numbers.

### Inferences
- **Lax tests: concrete failure modes for a single Gemma attempt.**
  - The repro checks only the exact example in the issue, so a shortcut or symptom-suppression fix passes it.
  - The repro never failed on the buggy code. It was skipped, or the failure came from a wrong import or path rather than the bug.
  - The repro asserts the model's own (mis)reading of the expected behaviour.
- **Requirements for a cheap single-attempt repro to be worth its calls.**
  - (a) Run it *before* the edit and confirm it fails for the reason stated in the issue.
  - (b) Include at least one variant input beyond the issue's literal example, such as other types, empty or None, the reversed or symmetric case, and other call paths. This is the cheapest available hedge against "lax" tests.
  - (c) Treat a passing repro as necessary, not sufficient.
- These are my inferences from CoHarden's operator taxonomy. They have not been tested at 31B.
- **Small models will often fail to write a correct repro.** SWE-Tester puts Qwen-32B at about 14% valid fail-to-pass. A hard "no submit until the repro passes" gate can therefore burn the budget on a broken repro. A soft gate is safer: try the repro, and if it cannot be made to fail on the buggy code within about 2 calls, fall back to existing tests and a diff review.

### Gaps
- I found no same-model, single-trajectory ablation of "with vs without reproduction step" on SWE-bench Verified for 7B-32B open models. CoHarden's backbones are all API models.
- I could not read the SWE-Tester result table in full.
- I found no data on how often small models' repro scripts pass on buggy code (false "reproduced").

## Q2. Patch selection with multiple samples: what a cheap 2-candidate variant could buy within one session

### Takeaway
All strong selection gains need k ≥ 5 and either trained verifiers or many generated tests; the details are in the prior notes. The new, budget-relevant evidence is from OpenHands' 2026 critic. Its early-stopping variant got most of the best-of-k benefit with about 1.35 attempts on average, but that needs a *trained* critic. Prompted reviewers, including SpecRover's frontier reviewer, sit near 50% precision.

Under a 5-6 minute single-sequence budget, a second candidate patch is affordable only as a *conditional* retry when the first verification fails. It is not a parallel sample.

### Cited Findings
- Low-k numbers already documented in the prior notes:
  - OpenHands critic: 60.6% to 66.4% at best of 5.
  - Critic early stopping: +17.7 pts over random at about 1.35 attempts, on the mixed-outcome subset.
  - R2E-Gym 32B: pass@1 34.4%, Best@26 51.0%.
  - SWE-Gym 32B: 20.6% to 32.0% at k=16.
  - Agentless: 32.0% from 40 samples, with an oracle bound of 42.0%.
  - Sources: [OpenHands 2026](https://openhands.dev/blog/20260305-learning-to-verify-ai-generated-code); [R2E-Gym](https://arxiv.org/html/2504.07164); [Agentless](https://arxiv.org/html/2407.01489v2)
- **SWE-PRM** (Sep 2025): a process reward model that intervenes *during* a single trajectory to flag looping, redundant exploration and failure to stop — [arXiv 2509.02360](https://arxiv.org/abs/2509.02360), abstract
  - SWE-bench Verified rose from 40.0% to 50.6% (+10.6 pts), using closed-source PRMs on open-weight policies.
  - Policies in the same paper's tables: SWE-agent-LM-32B 40.0%, Devstral-Small 34.0% or 30.0% base, via a search snippet.
  - Added cost is "as low as $0.2".
  - Taxonomy-guided feedback beat both unguided and action-prescriptive feedback, and it *shortened* trajectories.
  - The PRM is a separate, strong model, so this is a frontier-dependent result.
- **Weak reviewers auditing strong agents** (Oct 2026) — [arXiv 2610.01023](https://arxiv.org/abs/2610.01023)
  - Reviewer size was "not a consistent predictor" of review quality. What mattered was whether the review was grounded in decisive evidence.
  - Without official tests, the cascade used patch-caused static errors plus generated tests that fail on the unpatched repo.
  - It reached catch 0.76-0.80 but over-rejection 0.66-0.67, i.e. it rejects most correct patches.
  - The authors: "producing equally reliable checks without official tests remains the main bottleneck."

### Inferences
- **Feasible cheap variant inside one ADK run: a conditional retry, not best-of-2.**
  - After the first patch, run the self-verification gate (repro plus nearest existing tests).
  - Only if it fails clearly, revert and try one alternative hypothesis with the remaining calls.
  - This mirrors critic early stopping without a trained critic, at a cost of about 1.0-1.3x attempts on average.
  - Without a reliable executable signal, choosing between two candidate diffs via a same-model judge is unlikely to beat the first candidate, given the reviewer precision numbers in Q3.
- **Over-rejection is a real cost.** A reviewer that rejects about two-thirds of *correct* patches would destroy value if it triggered reverts. Any reviewer step should be allowed to *add* checks or small fixes, not to discard a patch that already passes the agent's own tests.

### Gaps
- I found no published Best@2 or Best@3 results for 7B-32B open SWE agents (as in the prior notes).
- I found no study of patch selection under a few-minute wall-clock cap.

## Q3. Critic/reviewer steps and self-critique: can small models verify their own patches, and when does it hurt?

### Takeaway
The general self-correction literature (2024) is consistently negative for *intrinsic* self-critique, meaning critique without external feedback:
- no prompted-LLM self-feedback reliably helps outside specially suited tasks;
- performance sometimes drops after self-correction.

The positive cases rely on execution feedback. In SWE, a frontier prompted reviewer (SpecRover, Claude 3.5 Sonnet) was only 64.7% accurate at 50% precision. For a 31B 4-bit model, reviewing a diff with no new execution evidence is likely neutral to harmful. A checklist review that *forces new execution* (run a variant input, run the nearest existing tests) is the defensible form.

### Cited Findings
- **Huang et al.** (DeepMind/UIUC, ICLR 2024) — [arXiv 2310.01798](https://arxiv.org/abs/2310.01798)
  - "LLMs struggle to self-correct their responses without external feedback, and at times, their performance even degrades after self-correction."
  - Earlier positive results relied on oracle labels.
  - Secondary summaries, unverified against the tables, report that GPT-3.5 on CommonSenseQA fell from 66.8% to 55.4% after self-correction — [liner summary](https://liner.com/review/large-language-models-cannot-selfcorrect-reasoning-yet)
- **Kamoi et al.** (TACL 2024, critical survey) — [arXiv 2406.01297](https://arxiv.org/abs/2406.01297)
  - (1) No prior work shows successful self-correction with feedback from prompted LLMs, except in tasks exceptionally suited to it.
  - (2) Self-correction works well when reliable external feedback exists.
  - (3) Large-scale fine-tuning enables self-correction.
- **Olausson et al., "Is Self-Repair a Silver Bullet for Code Generation?"** (ICLR 2024; Code Llama, GPT-3.5, GPT-4; HumanEval and APPS) — [arXiv 2306.09896](https://arxiv.org/abs/2306.09896); [ICLR](https://proceedings.iclr.cc/paper_files/paper/2024/hash/9ddc141bdbf9d1db510cefff56c586ad-Abstract-Conference.html)
  - Once the cost of repair is counted, gains are "often modest, vary significantly between subsets, and are sometimes not present at all."
  - Fresh i.i.d. sampling matched or beat repair, "especially when the budget is small".
  - The bottleneck is the quality of the feedback: a stronger model's feedback, or a human's, helped substantially. Human feedback gave 1.58x more repaired programs than GPT-4's self-feedback.
- **Self-Correction Bench** (Jul 2025): LLMs fail to correct errors in their *own* completions that they can correct when the same errors are presented as external input, the "self-correction blind spot". Mistral-Small-24B and Qwen3-32B often produced empty responses on correction attempts — [arXiv 2507.02778](https://arxiv.org/html/2507.02778v1), partly from a search snippet.
- **Terminal-agent self-verification** (2026; ten terminal agents; TerminalBench 2.1, SWE-bench Verified as OOD) — [arXiv 2609.38812](https://arxiv.org/abs/2609.38812)
  - Verification is nearly universal once a candidate exists, but it catches only 61.43% of incorrect candidates.
  - Only 49.36% of detected errors are then successfully repaired.
  - Net effect: about 30% of wrong candidates get fixed through self-verification (0.614 × 0.494, my arithmetic).
  - The fix that worked was training-based (distilled verification, +9.7 to +16.9 pts Pass@1 on Qwen3.5 backbones), not prompting.
- **SpecRover reviewer** (Claude 3.5 Sonnet) — [arXiv 2408.02232v4](https://arxiv.org/html/2408.02232v4)
  - Design: the reviewer sees the issue, the patch, the reproducer test, and the outputs and exit codes of the original and patched programs on that test. It decides on the patch and the test separately, with explanations.
  - On 119 Lite tasks it scored TP 26, TN 51, FP 26, FN 16: accuracy 64.7%, precision 50.0%, recall 61.9%. Precision was 48.3% without regression-test validation.
  - SpecRover also infers a natural-language "specification" (intended behaviour) per code location before patching, which is the requirement-extraction idea.
  - No with/without-reviewer ablation is reported.
- **SIEVE** (ICML 2026, small instruction-tuned models; GSM8K and HumanEval, not SWE) — [ICML 2026](https://icml.cc/virtual/2026/77914), via a snippet as in the prior notes
  - Naive self-check gave non-positive gains for all models.
  - An external verifier falsely accepted up to 89.5% of incorrect Gemma answers.
- Frontier-only positives, for contrast:
  - **Reflexion** (2023, GPT-4): HumanEval pass@1 80% to 91%, using self-generated unit tests as the feedback signal — [arXiv 2303.11366](https://arxiv.org/abs/2303.11366)
  - **Self-Refine** (2023): about 20% average improvement across 7 tasks with GPT-3.5/4 — [arXiv 2303.17651](https://arxiv.org/abs/2303.17651)
  - Both predate the critical re-evaluations above. Their gains came with large models and, for Reflexion, execution feedback.

### Inferences
- **Do not add a free-form "review your patch, is it correct?" step.** Expected answer: "yes" (overconfidence and the blind spot). Expected effect: neutral at best, harmful at worst if it triggers unnecessary rewrites.
- **Make the reviewer an evidence producer.** Each checklist item should require an action and an observed output:
  - name each behaviour the issue requires and point to the test or command that showed it;
  - run one input not in the issue;
  - run the existing test module for the edited file;
  - confirm the diff touches no test or config files.
  - This matches the "groundability, not scale" finding and SpecRover's reviewer, which sees execution outputs.
- **Separate context helps a little at most.** The blind-spot result suggests errors are easier to spot when presented as "someone else's patch". A reviewer sub-agent seeing only issue, diff and test outputs may beat in-context self-critique, but with a same-model reviewer the gain is unmeasured.

### Gaps
- I found no measurement of same-model reviewer accuracy for 7B-32B open models on SWE patches.
- I found no SWE-bench ablation for a prompted reviewer sub-agent with small models.
- I did not verify the Huang et al. per-dataset numbers against the paper.

## Q4. Iterative self-repair loops driven by test feedback: how many iterations help?

### Takeaway
Gains from test-feedback iterations saturate after about 2-3 rounds. When the budget is small, plain resampling is as good as or better than repair. With a single sequence and about 6 minutes, budget for one, at most two, "run, read failure, fix" cycles after the first edit.

### Cited Findings
- **CoHarden per-round results** (GPT-5-mini) — [arXiv 2607.19843](https://arxiv.org/html/2607.19843v1)
  - Resolved went from 61.0% after round 1, to 67.8% after round 2, to 69.4% final at K=5.
  - Gains are concentrated in the first rounds and saturate after about round 3.
  - A budget-matched plain self-refinement loop (K=5 "Ralph" baseline) reached only 63.8%. Iterations without a sharper signal (hardened tests) add little.
- **Self-repair (Olausson):** small-budget regimes favour sampling over repair, and repair quality is bounded by feedback quality — [arXiv 2306.09896](https://arxiv.org/abs/2306.09896)
- **Terminal agents:** about half of detected errors are still not repaired, even by strong agents — [arXiv 2609.38812](https://arxiv.org/abs/2609.38812)
- **SpecRover** allows up to 33 retries on regression failures, yet averages 309 s per issue with a frontier API model — [arXiv 2408.02232v4](https://arxiv.org/html/2408.02232v4)
- **"More with Less"**, a turn-control study (2025, SWE-bench Verified): capping turns at about the 75th percentile of the unconstrained distribution cut cost by about 24-68% with little effect on solve rate. Caps sometimes help by curbing repetitive loops — [Lacuna summary](https://lacuna.tiptreesystems.com/work/more-with-less-an-empirical-study-of-turn-control-strategies-for-efficient/wrk_f13a9c37ada912ac9d53f526bf5642f2), a secondary summary; the primary paper was not fetched.

### Inferences
- **Stop rule:** if two consecutive repair rounds leave the same failure, stop iterating and submit the best state, or revert to the last passing state. This is consistent with saturation after about 2-3 rounds and with turn caps preventing loops.
- The repair rounds that pay are those with *new information*: a different failing assertion, or a new variant input. Re-running the same check and rephrasing the same fix is the Ralph-style loop that underperformed.

### Gaps
- I found no iteration-count curves for 7B-32B models on SWE tasks specifically.
- I could not access the primary "More with Less" paper.

## Q5. Methods that reduce "incomplete fix" and "misread specification" failures

### Takeaway
"Plausible but wrong" fixes are common even among patches the benchmark counts as resolved:
- 29.6% of plausible patches behave differently from gold;
- about 6.2 pts of resolution-rate inflation on SWE-bench Verified.

The published mitigations are:
- specification inference before patching (SpecRover);
- tests hardened against mutation patches that encode typical wrong fixes (CoHarden: symptom suppression, incomplete fix, input-specific shortcut, behaviour substitution).

For a prompt-only agent, the transferable form is explicit requirement extraction plus variant-input checks.

### Cited Findings
- **PatchDiff** (Mar 2025; three SOTA tools on SWE-bench Verified) — [arXiv 2503.15223](https://arxiv.org/abs/2503.15223)
  - 7.8% of patches counted correct fail the full developer test suite.
  - 29.6% of plausible patches behave differently from the ground truth, and 28.6% of those were manually confirmed as certainly incorrect.
  - Combined inflation of reported resolution rates: 6.2 absolute pts.
  - Causes of divergence: 46.8% similar but divergent implementations; 27.3% patches changing *more* behaviour than gold.
- **Hidden validation tests catch these.** SWE-bench-style hidden tests check exact behaviour, so the "adapts more behaviour" and "divergent implementation" categories are a direct risk for pass-to-pass and fail-to-pass grading — [arXiv 2503.15223](https://arxiv.org/abs/2503.15223), which shows the gap exists even without the full suite.
- **CoHarden's mutation operators** define the failure classes. Hardening tests against them took Resolved from 61.0% to 69.4% (GPT-5-mini) — [arXiv 2607.19843](https://arxiv.org/html/2607.19843v1)
  - symptom suppression;
  - incomplete fix (only some cases handled);
  - input-specific shortcut;
  - behaviour substitution.
- **SpecRover's per-location specification inference**, with the reviewer checking the patch and test against the issue, gave a ">50% improvement in efficacy over AutoCodeRover" on full SWE-bench (19.31% resolved). The comparison bundles several changes, so the gain is not attributable to the spec step alone — [arXiv 2408.02232](https://arxiv.org/abs/2408.02232)
- **The 2026 evidence study** (frontier models; prior notes) found 26.9% of "fails on buggy, passes on candidate" checks also failed on the gold fix. The agent's own fail-to-pass checks often encoded a misread specification — [arXiv 2607.28871](https://www.alphaxiv.org/abs/2607.28871.md)

### Inferences
- **A low-cost, prompt-only protocol** derived from these sources (untested at 31B):
  1. Before editing, write a short numbered list of the required behaviours, quoting the issue.
  2. Also list all call sites and code paths with the same pattern (grep), because incomplete fixes often patch one path only.
  3. Make the repro assert each listed behaviour plus one adjacent variant.
  4. Before submitting, map each requirement to observed evidence.
  5. Check that the diff changes nothing beyond the requirements, to avoid the "adapts more behaviour than gold" risk to pass-to-pass tests.
- **Prefer fixing the root function over special-casing the issue's example.** Input-specific shortcuts and symptom suppression are named failure classes. A reviewer checklist item could ask "would this fix still work for a different input of the same kind?"

### Gaps
- I found no controlled ablation isolating "requirement extraction" or "edge-case enumeration" prompts on SWE-bench for any model size.
- I found no published distribution of failure categories (incomplete vs misread) for small-model SWE agents.

## Q6. Cost-effectiveness under strict time budgets

### Takeaway
Ranked by gain per extra minute for a single-sequence ~31B agent, using published ratios and the budget arithmetic above:
1. Targeted regression tests on the edited module. They are cheap (seconds), give +1 to +4% relative in selection pipelines, and protect pass-to-pass.
2. A repro that is run before *and* after the edit, with one variant input.
3. One evidence-grounded checklist review.
4. One conditional retry.

Multi-sample selection, MCTS and long refine loops do not fit, and their gains rely on trained verifiers or k ≥ 5. Turn caps near typical trajectory length lose little accuracy.

### Cited Findings
- **Regression-test cost** (prior notes):
  - Agentless: +1.3 pts for $0.01/issue — [Agentless](https://arxiv.org/html/2407.01489v2)
  - TestPrune: minimized suites run in 52 s vs about 24 min for full suites — [arXiv 2510.18270](https://arxiv.org/html/2510.18270v1)
- **Reproduction-test cost:**
  - Agentless: +5 pts for $0.25/issue at 40 samples — [Agentless](https://arxiv.org/html/2407.01489v2)
  - CoHarden: in-trajectory co-generation gave +2.5 pts at about 1.4x cost; full hardening gave +10.5 pts at about 2.2x the fix-only OpenHands cost (GPT-5-mini) — [arXiv 2607.19843](https://arxiv.org/html/2607.19843v1)
- **SpecRover** at about 5 minutes per issue (309 s) reached 31% on Lite with a frontier API model, so even frontier verification pipelines use about the whole budget available here — [arXiv 2408.02232v4](https://arxiv.org/html/2408.02232v4)
- **Turn caps** near the 75th percentile cut cost by 24-68% with little solve-rate loss — [Lacuna summary](https://lacuna.tiptreesystems.com/work/more-with-less-an-empirical-study-of-turn-control-strategies-for-efficient/wrk_f13a9c37ada912ac9d53f526bf5642f2)
- **SWE-Effi** (Sep 2025) — [arXiv 2509.09853](https://arxiv.org/abs/2509.09853), abstract only
  - It reports "expensive failures": agents spend most of their budget on tasks they cannot solve.
  - It also reports that token-budget and time-budget effectiveness trade off.
- **In-trajectory process supervision** (SWE-PRM) improved resolution and *shortened* trajectories, mainly by stopping loops and redundant exploration — [arXiv 2509.02360](https://arxiv.org/abs/2509.02360)
- **AgentDiet**, which trims trajectory context, cut cost with unchanged SWE-bench Verified performance — [arXiv 2509.23586](https://arxiv.org/html/2509.23586v2)

### Inferences
- **Time is mostly lost to failure, not verification.** Expensive failures and loops eat the budget. A cheap verification step that ends a doomed task early, and submits the best-so-far diff, is probably worth more than extra checks on tasks that are going well.
- **Verification actions to keep, by approximate token cost:**
  - run the repro before and after the edit: 2 calls, mostly execution time;
  - run the nearest existing test file, with a timeout so it stays bounded: 1 call;
  - a requirement-to-evidence checklist emitted as short text before `submit_patch`: about 200-400 tokens.
  - Together these are likely under 20% of the budget.
- **Verification actions to skip:** a second full attempt, a separate reviewer sub-agent re-reading the whole context (prefill cost on a 4-bit 31B on L4s), and more than 2 repair rounds on the same failure.
- **Labelling:** CoHarden, SpecRover, the evidence study and SWE-PRM are frontier or API-model results. Only SWE-Tester (Qwen-32B test generation), R2E-Gym, SWE-Gym and DeepSWE (prior notes) give 7B-32B evidence, and none of those measures single-attempt verification prompts.

### Gaps
- I found no published study of SWE agents under a fixed wall-clock cap of a few minutes with a local quantized model.
- I found no gain-per-minute figures for individual verification steps for open 30B-class models. The cost ratios above come from API-dollar costs with frontier models and may not transfer to local decode-bound inference.
- I did not read the primary SWE-Effi and "More with Less" papers in full.
