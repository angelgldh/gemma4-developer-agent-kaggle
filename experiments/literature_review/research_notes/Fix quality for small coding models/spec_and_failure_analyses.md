# Fix quality for small coding models: failure-mode analyses and statement understanding

Scope: empirical failure taxonomies of SWE-bench-style agents (fix quality vs localization vs process/budget), the underspecified share of tasks, incomplete/multi-location fixes, and statement-understanding techniques with measured effects. These notes build on `Coding agents for small models/scaffolds_and_localization.md` and `tools_prompts_pitfalls.md` and do not repeat them. Already covered there: the SWE-agent "incorrect or overly specific implementation" share of 52.0%, Agentless localization accuracy, SWE-Gym/SWE-smith loop and empty-patch rates, and the 53% of SWE-smith-32B failures that hit limits.

## Q1. What fraction of failures are fix quality vs localization vs iteration/tool use, and how does this shift with model strength?

### Takeaway
For strong 2024-2026 models, localization is no longer the main failure. The largest buckets are wrong or incomplete repair logic and failed verification or iteration. Localization dominates only in fixed pipelines (Agentless), on easy tasks, and for weak models. Even for strong agents, landing in the right file says little about success: 60-80% of failed patches touch the gold file, but under 30% touch the gold function. For weaker or small models the balance moves back toward localization misses, empty patches and loops, which the prior notes cover.

### Cited Findings
- **Liu et al., "An Empirical Study on Failures in Automated Issue Solving" (arXiv 2509.13941, Sep 2025).** The study covers SWE-bench Verified with OpenHands-CodeAct 2.1, Agentless 1.5 and "Tools + Claude", all on Claude 3.5 Sonnet. Its 150 sampled issues gave 342 failure instances, organised into 3 phases, 9 categories and 25 subcategories. — [arXiv 2509.13941](https://arxiv.org/html/2509.13941v1)
  - **Phases.** The three phases are A Localization, B Repair and C Iterative Verification.
    - Localization has two categories. A1 is "Issue Misleading". A2 is "Superficial Information Matching", which covers matching on keywords, referenced code and stack traces.
    - Repair has four categories:
      - B1, Fix Strategy Defects: specific-case overfitting, evasive repair, redundant erroneous implementation.
      - B2, Implementation Details: logic errors, boundary handling, data processing, insufficient domain knowledge.
      - B3, Incomplete Repair: ignoring explicit dependencies, ignoring semantic dependencies.
      - B4, Issue Interference: following the issue's prescriptive suggestion and breaking other cases.
    - Iterative Verification has three categories. C1 is reproduction or verification failure, including misreading reproduction output. C2 is iteration anomalies: non-progressive iteration, blind strategy switching, validation retreat. C3 is Context Amnesia.
  - **Phase shares by tool.**
    - Agentless: 51.3% of failed issues contain a localization error.
    - OpenHands: 49.1% contain an iteration and validation error.
    - Tools + Claude: 51.7% contain an iteration and validation error.
  - **Difficulty.**
    - Localization failures are most common on easy tasks: 41% for OpenHands, 39% for Tools + Claude.
    - OpenHands iteration and validation failures rise from 27% on easy tasks to 64% on hard tasks.
  - **Root causes.** The authors code root causes as flawed reasoning (about 65%), knowledge deficiency (about 25%) and environment friction (about 10%). Flawed-reasoning failures took 3.5 times more steps than successes.
  - **Multi-file issues.**
    - Single-file fixes succeeded 55-58% of the time. Multi-file fixes succeeded at 25.3% (OpenHands), 18.3% (Agentless) and 11.3% (Tools + Claude).
    - Only 6 of 497 successful Agentless patches touched more than one file.
  - **Expert-Executor mitigation.** A second "expert" agent reviews the executor periodically (every 25 rounds, 40 rounds total). It solved 24 of the 108 issues OpenHands had failed (22.2%), mostly by fixing reproduction-output misreading (6), evasive repair (5) and control-flow defects (5). The comparison with OpenHands on Claude 4 Sonnet (7 of 108) is not controlled, because the backbones differ.
  - The text gives no per-subcategory percentages; those are only in figures. Annotator kappa was 0.72-0.77.
- **"Characterizing the Failure Modes of LLMs in Resolving Real-World GitHub Issues" (arXiv 2605.12270, May 2026).** The study covers Claude 4.5 Sonnet, Gemini 3 Pro and GPT-5 on SWE-bench Verified, with 243 failed attempts analysed out of 900 trials, using a 5-stage, 11-category taxonomy. — [arXiv 2605.12270](https://arxiv.org/pdf/2605.12270); [summary page](https://arxiv.deeppaper.ai/papers/2605.12270v1)
  - "Strategy formulation and logic synthesis" is the most error-prone stage, followed by problem understanding. Localization has the lowest failure rate.
  - Harnesses "occasionally misjudge correct patches" because of superficial discrepancies or hidden constraints.
  - The PDF could not be text-extracted, so per-stage counts were not obtained.
- **"Understanding Code Agent Behaviour" (arXiv 2511.00197, Nov 2025).** The study compares OpenHands, SWE-agent and Prometheus trajectories on SWE-bench Lite and Verified. — [arXiv 2511.00197](https://arxiv.org/html/2511.00197v1)
  - **Failed patches that still touch the gold file.**

    | Agent | Lite | Verified |
    |---|---|---|
    | OpenHands | 79.8% | 62.7% |
    | SWE-agent | 81.4% | 59.3% |
    | Prometheus | 72.5% | 67.1% |

    Only 13.8-27.2% of failed patches touch the gold function.
  - Successful patches match the gold file 92.2-97.3% of the time.
  - Hunk-level proximity (within 5 lines) predicts success. "Perfect fault localisation is neither necessary nor sufficient."
  - Failed trajectories are longer. On Verified, OpenHands averages 54 steps on successes and 98.6 on failures.
  - Some agents "kept hitting errors and patching them with extra code rather than revisiting their hypothesis".
- **"Beyond Accuracy: Behavioral Dynamics of Agentic Multi-Hunk Repair" (arXiv 2511.11012, Nov 2025).** The study tests Claude Code, Codex, Gemini-cli and Qwen Code on 372 Defects4J bugs plus 32 SWE-bench Verified multi-hunk bugs. — [arXiv 2511.11012](https://arxiv.org/html/2511.11012v1)
  - **Weaker agents fail more.** Gemini-cli and Qwen Code fixed only 18-48% of bugs, against 64-100% for Claude Code and Codex.
  - **Missed required files** (did not modify every ground-truth file): Qwen Code about 61.8%, Gemini-cli about 53.5%, Claude Code about 36.0%, Codex 25.0%.
  - **Failure signatures differ by agent.**
    - Weak agents over-modify without validating. Gemini-cli's WRITE share was 41.7% on failures against 25.6% on passes. WRITE, WRITE, WRITE was its most common failing sequence.
    - Strong agents over-explore without acting. Claude Code's SEARCH share rose from 8.9% to 13.9% on failures.
  - **Zero-effect patches.** Weak agents often produce repairs that change nothing in the tests: Qwen Code 59.9%, Gemini-cli 43.5%, Claude Code 5.6%.
- **SWE-Bench+ (arXiv 2410.06992, Oct 2024).** The authors audited 251 "passing" SWE-Agent + GPT-4 patches on SWE-bench Full. — [arXiv 2410.06992v2](https://arxiv.org/html/2410.06992v2)
  - **Breakdown of the 251 passing patches.**

    | Category | Share |
    |---|---|
    | Solution leaked in the issue text | 32.67% |
    | Incorrect fix that passed weak tests | 12.75% |
    | Incomplete fix that passed weak tests | 14.74% |
    | Changed different files or functions | 3.59% |
    | Different but correct | 30.27% |
    | More comprehensive than gold | 5.98% |

  - Incomplete fixes that passed were 9.82% of Verified passes and 5.56% of Lite passes.
  - **Score drops after removing suspicious fixes.** Verified falls from 22.4% to 10.0%, Lite from 18.0% to 9.33%.
- **SpecRover (arXiv 2408.02232, Aug-Dec 2024, ICSE 2025).** Of 93 test-passing Lite patches, only 56 (60.2%) were semantically equivalent to the gold patch. — [arXiv 2408.02232v4](https://arxiv.org/html/2408.02232v4)

### Inferences
- The failure mass moves with model strength.
  - Weak models fail on process: loops, empty or zero-effect patches, and missed files (prior notes, and the multi-hunk paper's Qwen Code and Gemini-cli numbers).
  - Mid-to-strong models fail on repair logic and verification.
  - Our 31B Gemma judge labels ("fix_incomplete", "misread_spec") put us in the second regime, consistent with Liu et al. and 2605.12270. So the remaining headroom is more about fix quality and verification than about localization.
- "Right file, wrong function or wrong hunk" is the typical failed state. A prompt step that checks *which function's behaviour the issue describes*, and not only the file, targets the documented gap: about 60-80% file hits against under 30% function hits in failures.
- Liu et al.'s B1.1 "Specific Case Overfitting" and B3 "Incomplete Repair" correspond directly to our "fix_incomplete" label. Their B4 "Issue Interference" and A1 "Issue Misleading" correspond to "misread_spec". Their C1.3 "Reproduction Output Misreading" was the category the expert reviewer fixed most, which argues for a short self-review step before submit.
- Our own pass rates are probably inflated by weak hidden tests in some public tasks, and deflated by over-strict ones in others. Leakage-style issues that contain the solution are less likely in PR-title statements.

### Gaps
- There are no per-subcategory percentages for B3 (incomplete) or B4/A1 (misread) in Liu et al.; they appear only in figures, which I could not read.
- Per-stage counts for 2605.12270 are missing, because the PDF text could not be extracted.
- No study found gives a failure taxonomy specifically for 7-35B open models in agent loops beyond the loop and empty-patch statistics already in the prior notes.

## Q2. How often do hidden tests require details not inferable from the statement (underspecified or unsolvable share)?

### Takeaway
Underspecification and over-strict tests are common in raw SWE-bench: most of the 1,699 annotated samples were filtered out to make Verified. Even Verified keeps a residue of roughly 5-10% of tasks that are wrong or unsolvable, plus weak-test instances. Removing detail from statements costs a lot: dropping to an intent-only summary lowers resolve rates by about 10-17 points for strong models and roughly halves them for weak ones.

### Cited Findings
- **OpenAI's SWE-bench Verified annotation (Aug 2024).**
  - 93 Python developers annotated 1,699 random SWE-bench samples on three axes, three annotators each: underspecified problem statement, unit tests that unfairly reject valid solutions, and other issues. Labels 2-3, the severe ones, led to discarding. 500 samples were then drawn as Verified. — [SWE-Bench+ / TDD-Bench descriptions via search](https://arxiv.org/pdf/2412.02883); [OpenAI announcement](https://openai.com/index/introducing-swe-bench-verified/) (403 at fetch)
  - A secondary summary reports 68.3% of samples filtered. — [LongTermWiki summary](https://www.longtermwiki.com/source/e1f512a932def9e2) (secondary; not checked against OpenAI text)
- **Epoch AI** estimates that about 5-10% of SWE-bench Verified issues are still incorrect or unsolvable. — [Epoch AI, What does SWE-bench Verified measure](https://epochai.substack.com/p/what-skills-does-swe-bench-verified-evaluate)
- **OpenAI stopped reporting SWE-bench Verified** in Feb 2026 and recommended SWE-bench Pro instead. — [OpenAI, Why we no longer evaluate SWE-bench Verified](https://openai.com/index/why-we-no-longer-evaluate-swe-bench-verified/) (from search snippet)
- **UTBoost (ACL 2025, arXiv 2506.09289).** — [UTBoost](https://arxiv.org/html/2506.09289v1); [Kang blog](https://ddkang.substack.com/p/swe-bench-verified-is-flawed-despite)
  - LLM-generated extra tests found 36 instances with insufficient tests (26 of 500 in Verified).
  - 345 erroneous patches had been labelled as passing: 176 on Lite, 169 on Verified.
  - Rankings changed for 40.9% of Lite and 24.4% of Verified leaderboard entries.
- **Ambig-SWE (ICLR 2026).** GPT-4o rewrote SWE-bench Verified issues into "Hidden" versions that keep the intent but drop file paths, reproduction steps and edge cases. — [Ambig-SWE notes](https://en.papernotes.org/ICLR2026/code_intelligence/ambig-swe_interactive_agents_to_overcome_underspecificity_in_software_engineerin/); [paper (alphaXiv)](https://www.alphaxiv.org/abs/2603.26233.md)
  - **Resolve rates (%).**

    | Model | Hidden | Interaction | Full |
    |---|---|---|---|
    | Claude Sonnet 4 | 49.0 | 52.4 | 58.8 |
    | Qwen3 Coder | 45.6 | 53.6 | 59.2 |
    | Claude 3.5 Sonnet | 27.3 | 35.0 | 43.8 |
    | Haiku 3.5 | 13.0 | 20.8 | 26.0 |
    | DeepSeek-v2 | 2.0 | 7.2 | 12.2 |
    | Llama 70B | 1.4 | 3.6 | 6.6 |

  - **Detecting underspecification.** Qwen3 Coder never detected it (FNR 1.0). Claude 4 reached 0.89 accuracy.
  - **What helps whom.** "Navigational" information such as file paths helps weaker models most. Strong models can find code themselves.
  - The recovery percentages on the summary page do not match its own table. Treat the "up to 74%" headline with caution.
- **Issue quality and repair systems.** A study of 7 repair systems on SWE-bench Lite found issue quality (Xia et al.'s metrics) significantly affects effectiveness. When the issue is already clear, reproduction can mislead the LLM. — [Dissecting / related study via search](https://arxiv.org/pdf/2506.17208) (snippet; exact paper attribution unverified)
- **2605.12270 also reports** that harnesses misjudge correct patches because of "hidden constraints". — [arXiv 2605.12270](https://arxiv.org/pdf/2605.12270)

### Inferences
- Our hidden tasks have PR-title statements, so they are closer to Ambig-SWE's "Hidden" condition than to full issues. Expect a large irreducible loss.
- The recoverable part is information the agent can get from the repo itself: code, tests, docs, and similar functions. Since interaction is impossible, the substitute for "asking" is targeted exploration. Navigational facts are the type that helps weak models most.
- Some "misread_spec" labels in our judge data are likely tasks whose hidden tests check exact names or messages that are not inferable from the statement. Do not over-tune prompts on those. Label them "unsolvable-from-statement" where the gold patch introduces names or strings absent from both the statement and the repo.

### Gaps
- I could not fetch OpenAI's exact per-criterion rates. I recall figures of about 38% underspecified and about 61% with unfair tests, but they are **not verified** here; the only surfaced number is the secondary 68.3% filtered.
- No source measures how often hidden tests check exact error messages or names.

## Q3. Incomplete fixes and missed secondary locations: how common, and what finds all locations?

### Takeaway
Multi-location fixes are common and agents handle them badly. About 44% of SWE-bench Verified instances are multi-hunk, and multi-file success is about half the single-file rate or less. Agents edit local context and miss coordinated changes. Measured remedies are structure-aware retrieval (AST or graph indexes) and validation after each edit; gains are modest and mostly for weaker agents.

### Cited Findings
- **HunkSWE.** 220 of 500 SWE-bench Verified instances (44%) are multi-hunk. — [arXiv 2511.11012](https://arxiv.org/html/2511.11012v1)
- **Unsolved bugs are more spread out.**
  - The 10 bugs no agent solved averaged 6.0 hunks, against 3.86 across the dataset.
  - Unfixed bugs have higher hunk divergence: a median of 0.46-0.58, against 0.33-0.41 for fixed bugs.
  - Accuracy falls on the most dispersed "Fragment" class: Qwen Code 0%, Gemini-cli 18%, Codex 64%. — [arXiv 2511.11012](https://arxiv.org/html/2511.11012v1)
- **Maple** (an AST-indexed, scope-driven context MCP tool), tested on a 50-bug subset:
  - Gemini-cli accuracy rose from 40% to 52% and localization from 32% to 42%.
  - Qwen Code accuracy rose from 22% to 24% and localization stayed flat.
  - The paper recommends validating after each edit and divergence-aware retrieval. — [arXiv 2511.11012](https://arxiv.org/html/2511.11012v1)
- **Liu et al.** Multi-file success was 11-25% against 55-58% single-file. Incomplete Repair arises from "ignoring explicit dependencies" (callers, overrides) and "ignoring semantic dependencies" (parallel code that must change consistently). — [arXiv 2509.13941](https://arxiv.org/html/2509.13941v1)
- **SWE-Bench+.** 14.74% of passing SWE-Agent+GPT-4 patches on Full were incomplete fixes that the weak tests did not catch. Incomplete fixes are therefore also hidden inside reported "successes". — [arXiv 2410.06992v2](https://arxiv.org/html/2410.06992v2)
- **Liu et al., Agentless.** In 12 of 13 issues whose gold fix spanned several files, Agentless still passed with single-file edits. So the gold patch footprint overstates how many locations the tests require. — [arXiv 2509.13941](https://arxiv.org/html/2509.13941v1)
- **CodeScout's pre-exploration** builds an AST knowledge graph (inheritance, signatures, imports, scope) and proposes 5-15 exploration targets per issue. That is a "find all related places" step done before the agent runs (results in Q4). — [arXiv 2603.05744](https://arxiv.org/html/2603.05744)

### Inferences
- For our agent, a mandatory "sibling sweep" after the first edit is the cheapest analogue of Maple or a dependency check. Concretely:
  - grep the edited symbol and pattern across the repo, and check callers and overrides with the graph tools;
  - check parallel variants such as sync/async, other backends, and docs_src examples;
  - then either edit them or state why not.
- The multi-hunk paper shows weak agents fail by writing repeatedly without validating. Pair the sweep with "run the reproduction after each edit".
- Do not force edits everywhere. Liu et al. show single-location fixes often suffice. The rule should be "check all occurrences and decide", not "edit all occurrences".

### Gaps
- I found no study isolating sibling-specific misses (async twins, docs examples) as a category with a rate.
- No measured effect was found for a prompt-only "search all occurrences" instruction without a new tool.

## Q4. Which requirement-extraction or specification techniques have measured benefits?

### Takeaway
The best-measured gains come from enriching or deriving the specification *before* or *alongside* patching:
- CodeScout's pre-explored, rewritten problem statement: +8-13% relative on Verified.
- SpecRover's function-level intent summaries plus reproducer plus reviewer: Lite 19.0% to 31.0% over AutoCodeRover.
- Expert review of the executor: 22% of previously failed issues solved.

Letting the agent rewrite the statement inside its own trajectory *hurt* in CodeScout. That suggests a separate, structured step, which in our case could be a sub-agent or a fixed first phase. Component-level ablations are scarce, and none use models as small as ours.

### Cited Findings
- **CodeScout (arXiv 2603.05744, Mar 2026; Findings of ACL 2026).** — [arXiv 2603.05744](https://arxiv.org/html/2603.05744)
  - **Method.** Before the agent runs, the pipeline builds an AST knowledge graph and asks an LLM for exploration targets. It then scores each target 0-10 for relevance, with role, fix hints and alternative hypotheses, and filters by threshold. Finally it synthesises a new statement with sections: Enhanced Issue Description, Reproduction Steps, Expected Behavior, Exploration Hints, Fix Hints. This takes about 9 LLM calls per issue.
  - **SWE-agent resolved counts on Verified.**
    - DeepSeek R1: 114 to 125.
    - GPT-5-mini: 194 to 209.
    - Qwen3 Coder: 183 to 207, or +13.1% relative.
  - **In-trajectory self-augmentation hurt.** When the agent rewrote the statement itself:
    - DeepSeek R1: 114 to 109.
    - GPT-5-mini: 194 to 177.
    - Qwen3 Coder: 183 to 158.
  - **Ablations.** Without relevance filtering, gains mostly vanished (Qwen3 Coder 190, GPT-5-mini 190, below its default of 194). BM25 entity selection gave smaller gains than LLM scoping.
  - **A better enhancer helps a weaker runtime model.** DeepSeek R1 rose from 108 to 164 when Qwen3 Coder wrote its statements.
- **SpecRover (arXiv 2408.02232, ICSE 2025).** — [arXiv 2408.02232v4](https://arxiv.org/html/2408.02232v4)
  - **Pipeline.** A reproducer agent writes a test. Context retrieval writes a natural-language *intended-behaviour summary per relevant function*. A patching agent uses those summaries. A reviewer judges patch and test together against the issue. Failures retry, up to 33 times. The backbone is Claude 3.5 Sonnet at temperature 0.
  - **Results.** Full SWE-bench rose from 12.42% to 19.31%, and Lite from 19.0% to 31.0%, against AutoCodeRover on GPT-4. Cost was $0.65 and 309 s per issue.
  - **Confounds.** The backbone changed between the two systems, and there are no per-component ablations.
  - **Function summaries matched the developer's PR-title intent in 72 of 101 issues (71%).**
  - **Reviewer accuracy.** Accuracy was 64.7%, precision 50.0%, recall 61.9%. As a gate the reviewer is only moderately reliable.
- **Expert-Executor (Liu et al.).** A periodic expert review of the executor's trajectory fixed misread reproduction output, evasive repairs and control-flow defects: 24 of 108 previously failed issues. — [arXiv 2509.13941](https://arxiv.org/html/2509.13941v1)
- **SWE-smith issue-text ablation (arXiv 2504.21798).** The student model was Qwen2.5-Coder-7B, evaluated on Verified. — [SWE-smith](https://arxiv.org/html/2504.21798v2)
  - Training on trajectories from different statement types gave fixed template 6.4%, fail-to-pass test given 7.3%, LM-generated 7.7%, and original issue 7.8%.
  - Giving the fail-to-pass test made the model skip reproduction: reproduction attempts fell from 379 of 500 runs to 127.
- **Ambig-SWE.** Clarification interaction recovers part of the loss from hidden information (Q2 table). Models rarely recognise underspecification unprompted. — [Ambig-SWE notes](https://en.papernotes.org/ICLR2026/code_intelligence/ambig-swe_interactive_agents_to_overcome_underspecificity_in_software_engineerin/)
- **Prior-notes cross-reference.** SWE-agent's top failure was "incorrect or overly specific implementation" (52.0%), which argues for "fix the general root cause". — see `tools_prompts_pitfalls.md`

### Inferences
- **[ACTIONABLE]** Implement a CodeScout-like "spec phase" as a *separate* step: a sub-agent or a fixed first section of the routine that produces a structured restatement. Use these fields:
  - expected behaviour;
  - reproduction steps;
  - affected functions with their intended behaviour (SpecRover-style one-line summaries);
  - related locations to check;
  - alternative interpretations.

  The fields map to CodeScout's measured sections. Keep exploration targets relevance-filtered: without filtering, gains vanished.
- The in-trajectory rewrite result is a warning. Asking the same agent to "first rewrite the issue" mid-loop may cost budget and anchor it on a wrong reading. A sub-agent with its own short budget, whose output is handed to the fixer, is closer to the measured win. This is an untested inference for 31B models.
- Because the enhancer quality transferred (R1 108 to 164), the spec phase is where 31B-class reasoning should be spent. On our single base model, consider thinking mode for the spec sub-agent only.
- Reviewer gates are only about 50% precise (SpecRover). Use a self-review checklist to *trigger one more check* (siblings, edge cases, the statement's exact wording), not to reject patches.

### Gaps
- No component-level ablation was found for "requirement checklist", "acceptance criteria" or "think about edge cases" prompts on SWE-bench.
- No technique was evaluated with models of 31B or less, apart from the SWE-smith training ablation.
- CodeScout's "up to 27 additional issues" headline does not match its tables (the largest gain is +24).

## Q5. Misread or terse specifications (PR-title style): how to infer intended behaviour, and how statement style affects success

### Takeaway
Direct evidence on PR-title-only statements is thin. The closest proxies all show large drops when detail is removed: Ambig-SWE's intent-only "Hidden" issues, and SWE-smith's templates. The measured ways to recover intent come from the repo itself: pre-exploration (CodeScout), function-level intent summaries (SpecRover, whose summaries matched PR-title intent 71% of the time), and reproduction tests. Prescriptive or misleading hints in the issue are themselves a failure source (Liu A1/B4).

### Cited Findings
- **Removing detail costs a lot (Ambig-SWE).** Removing file paths, reproduction steps and edge cases drops strong models about 10 points (Claude 4: 58.8 to 49.0) and roughly halves weaker ones (Haiku 3.5: 26.0 to 13.0; Llama 70B: 6.6 to 1.4). — [Ambig-SWE notes](https://en.papernotes.org/ICLR2026/code_intelligence/ambig-swe_interactive_agents_to_overcome_underspecificity_in_software_engineerin/)
- **CodeScout's synthesis** targets exactly "underspecified user requests". It adds expected behaviour and reproduction steps inferred from code. — [arXiv 2603.05744](https://arxiv.org/html/2603.05744)
- **Liu et al. on misleading issues.** "Issue Misleading" (A1) and "Issue Interference" (B4) cover agents that follow the issue's suggested fix or misleading pointers. In sympy-15599 the suggested change fixed one case and broke others. "Superficial Information Matching" (A2) covers localising by keywords or stack traces. — [arXiv 2509.13941](https://arxiv.org/html/2509.13941v1)
- **Case studies of misidentified domains.** In django-11964 two agents misidentified the problem domain. — [arXiv 2511.00197](https://arxiv.org/html/2511.00197v1)
- **Clear issues and reproduction.** When the issue is clear, reproduction can mislead and reduce focus on the description. — [search snippet, issue-quality study](https://arxiv.org/pdf/2506.17208) (attribution unverified)

### Inferences
- **[ACTIONABLE]** For PR-title statements, add an "intent recovery" step before editing:
  1. Parse the title into the verb and the object, plus any named API or option.
  2. Find existing tests and docs for that API to learn the conventions: naming, error message style, return types.
  3. Find similar past features in the repo, such as an analogous option already implemented elsewhere, and mirror their pattern.
  4. Write down the expected behaviour and two or three edge cases before editing.

  This is the offline equivalent of the "informational" questions in Ambig-SWE.
- Treat any implementation suggestion in the statement as a hypothesis, not an instruction. Check it against the other call sites (B4).
- Git history ("git log for similar changes") as an intent source has no measured result in the literature found. It is plausible but unvalidated, and the snapshots may lack history anyway.

### Gaps
- No study directly compares PR-title-only statements with full issue statements on agent resolve rate.
- No measured effect was found for mining existing tests, docs or git history for intended behaviour in SWE agents, beyond reproduction-test generation (covered in `verification_and_test_time_scaling.md`).
