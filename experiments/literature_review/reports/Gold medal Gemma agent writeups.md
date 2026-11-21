# Fold the pipeline back into one solver

The eight gold-medal write-ups agree on one main result. **No harness, prompt, pipeline, sampling or LoRA change measurably raised the solve rate of Gemma 4 31B beyond run-to-run noise.** Changes moved failures between "wrong patch" and "empty patch", or between categories, while solves stayed flat. On this point the eight papers agree more firmly than on anything else.

The same evidence speaks directly against our current direction. Three write-ups found that multi-agent pipelines tie with or lose to a single solver. Sub-agents told to stop early go on to fix the issue anyway, and parallel helpers eat the shared budget. One write-up replayed exact failure contexts 416 times and recovered the right decision once, so several candidates drawn from the same analysis will mostly repeat the same mistake. Two write-ups gave the agent perfect or improved localisation and solved the same number of tasks. **v6 (analyst, then two parallel fixers, then a selector) is therefore the design these papers predict will tie or lose, and its leaderboard reading cannot validate it either way.**

What the papers do support is mostly defensive:

- a per-task cap that guarantees the 12-hour fit;
- tool-call shapes that cannot hang or corrupt the vLLM gemma4 parser;
- one solver whose first steps are fixed scripts, with their output placed in its context rather than offered as optional tools;
- evaluation that drops unsolvable public tasks and treats any difference under about 4 tasks as noise.

The single strongest signal for raising the ceiling is still untested in a submission. Gemma's success rate on hard tasks rose from 3.4% to 35% when it was handed the results of experiments designed to expose the bug. That points to harness-run experiments whose output the model sees, not more candidates and not better localisation.

## What each write-up did and what it found

The table gives the headline of each paper. The paragraphs after it give the evidence and what carries over to our bundle.

| Write-up | What they built | Headline number | Verdict for us |
|---|---|---|---|
| Moving Failures Around (+ repo) | single ADK agent, 21 stdlib scripts, footer "flow engine" | interventions moved up to 14/113 tasks between wrong and empty; solves within ±1 | port the footer/MEMO and the "show, do not instruct" principle; build harness-run experiments |
| Git History as a Gym | 366 verified practice tasks; LoRA self-training | 17–20 of 46 for every design; adapters 33 → 23/27 | use the tasks as a larger eval; no pipelines; no LoRA |
| Where to Edit? | complete `ast` index + BM25 skill; solvability census | file@5 0.48 → 0.82, but resolution 20 vs 19 | localisation is not the bottleneck; drop Kaggle-unsolvable tasks |
| Evolving Rewards for RSI | genetic search over self-training rewards (E2B, IFEval/GSM8K) | +1.5 / +0.2 pp | barely relevant; borrow "behavioural dedup" |
| Capability Without Reliability | exact-context replay of 13 failure turns | 0/208 recovered at T=0.2, 1/208 at T=1.0 | re-sampling late does not fix failures; candidates must differ early |
| What Moves a Gemma 4 Coding Agent? | pre-registered paired A/B tests, parser fuzzing | no change beat control; list args hang the parser in 21.5% of perturbed calls | audit our call shapes; add use checks; noise model |
| Collapsed Code Embeddings | localisation benchmark; hybrid retrieval; Gemma rerank | oracle file hints: 23 vs 23 of 40 | confirms dropping graph and embedding tools; repair is the bottleneck |
| Two Old GPUs and a Glass Box | capture proxy, failure dashboard, A/A noise tooling | 7 → 14/58, but 4 of 23 screened ideas passed, exactly what luck predicts | A/A-calibrate our probe sets; size an idea's ceiling before building it |

### Moving Failures Around: change what the model sees, not what it is told

Specian ran more than 30 agent versions and about 2,800 episodes paced at the real decode speed. The agent was one declarative ADK agent with a single skill of stdlib scripts: locate, show, search, edit, run and check_patch. A `flow.py` engine appends a footer under every result. The footer names the next call with its arguments filled in, gives a budget line, refuses repeated calls, and adds a `MEMO:` line that restates the task after ADK compaction. The budget was 8 minutes, 28 calls and 4,096 thinking tokens ([Moving Failures](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around); [repo](https://github.com/lspecian/gemma4-moving-failures)).

The central result is that **changing when the harness pushes the model to edit, adding a review, or giving it more time moved up to 14 of 113 tasks between "wrong patch" and "no patch"; solves stayed within ±1**. A verify gate changed the wrong/empty split from 55/15 to 41/29 at 43 → 43 passes. Two parallel search sub-agents went from 15 to 13 passes while empty patches rose from 4 to 18 ([Moving Failures](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)).

Gemma followed "read" suggestions 70% of the time and "edit" suggestions 0–9% of the time. A ready-made probe tool was used in 2 of 46 attempts. Delivering the repository's own tests of the code being read did not change outcomes (46 vs 45 solves).

What did help was a handoff experiment on 23 tasks that some DeepSeek run solved and no Gemma run did. When Gemma continued from the strong model's tool calls and results, its success rose from **3.4% to 35%**, and to 44% when the strong model's reasoning was included as well. The strong model had run **4.4 experiments before its first edit, against Gemma's 1.7**. One of them compared a reference implementation over generated inputs and printed every mismatch.

Of 134 wrong patches, **49% missed a name, message or behaviour the hidden tests expect but the issue does not state**. Wrong logic was 19% and wrong location 14%. No gold patch longer than 80 lines was ever solved (0/9). All three LoRA approaches (a scripted oracle, RFT on the agent's own passes, DeepSeek distillation) failed to raise solves.

On the leaderboard, essentially the same bundle scored **0.12–0.24**. The 0.24 came from resubmitting a 0.15 bundle unchanged. The author warns that the author's own early speed estimate (12 tok/s instead of the measured 35) had reversed the whole diagnosis.

The repo adds two hard constraints for anyone writing skill scripts. Footers must use a quote-free `key=value` notation, "never JSON and never arrays", because "copied JSON quotes and array args break Kaggle's vLLM Gemma 4 tool parser (hang, or file_path/skill_name swallowed into args)". And ADK compaction at 14,336 tokens drops all tool results, so a context overflow is graded as an empty patch ([flow.py](https://github.com/lspecian/gemma4-moving-failures/blob/main/agent/skills/repo-tools/scripts/flow.py)).

For us, the transferable idea is the principle: produce the decisive facts with the harness and print them, rather than asking the model to go and get them. The scripts themselves only guarded Gemma against its own failure modes. They beat a stock-tools agent 46 vs 40 (p = 0.24) and tied it 34:34 on unseen repositories.

### Git History as a Gym: a bigger yardstick, and pipelines that collapse

Idris bin Yacoob mined first-parent histories of 8 projects whose packages ship in the sandbox, starting from 909 candidate commits. He validated them with the official verifier (the reference fix must pass, the empty patch must fail) and kept **366 tasks** ([Git History Gym](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/new-writeup-1792515810319)).

With a 95% CI of about ±5 points on 366 tasks, compared with ±14 on 46, he showed that very different designs land on one plateau. The localisation-first solver resolved 20 of 46, the strongest public recipe 19, and a solver in an isolated sub-agent 18. "Planners, tool restrictions and review panels never beat a single solver."

Two mechanisms explain the collapse. First, **a locator told to search once and stop went on to fix the issue in 16–35 of 40 tasks**: the harness task message ("fix the issue") outranks the system instruction. Second, ADK compaction at 14,336 tokens hit 38 of 40 tasks in one run, first at a median of 114 s. It drops the verbatim issue and every tool result.

Every adapter hurt or failed to help on the 66 held-out tasks:

- Teacher distillation on 2,461 trajectories: 18 → 13 of 46.
- Self-training adapter 1: 33 → 23.
- Self-training adapter 2: 33 → 27, and it exceeded the scorer's time limit.

The leaderboard ordered bundles differently from the held-out set. Its best reading (v24, 0.24) came from a bundle that resolved 10 fewer held-out tasks.

Several smaller findings are useful to us:

- Keeping the announced call cap at 28 while raising the hard cap to 40 helped on held-out tasks (33 vs 23, p = 0.013).
- Thinking off halved resolution.
- Gemma 4 12B resolved 9 of 46 against 19 for 31B.
- **A patch that overlaps at least 80% with another run's patch resolves 75% of the time, a dissimilar one 24%.**

The gym itself is the most portable asset: public, in harness format, with a ready-made Jinja + Typer held-out split.

### Where to Edit?: localisation improves, resolution does not

The same author audited the provided code graphs. They have one edge type (all 460,018 edges are `calls`) and no async definitions, so all 56 async targets are unreachable. Similarity search is keyed on node names only.

A complete in-sandbox `ast` index with BM25 and a prior favouring importable library code raised **file@5 from 0.48 to 0.82 and fn@5 from 0.29 to 0.55**, with no learned components. Graph propagation and symbol-mention boosts did not help ([Where to Edit?](https://www.kaggle.com/w/119938)).

The end-to-end result is the important one: **the best codegraph agent resolved 20 of 46 solvable tasks against 19 for the grep-based public agent (18 in common, p = 1.0)**. Failures moved "from where to how". On 33 dev tasks only one patch edited a wrong file. Nine edited the reference fix's own lines and still failed, six edited the right file elsewhere, and **9 ran out of time before any edit**.

Two behavioural facts matter for ADK design. With codegraph offered as an optional skill, the coder still opened with grep in 8 of 10 tasks. Making `locate` the fixed first step of a single solver raised adoption to 37 of 40.

The census is the other key contribution. **Only 71 of 129 public tasks are solvable in the provided sandbox**: 55 fail with their own reference fix and 3 pass unpatched. Requests is 0 of 13 and HTTPX 0 of 1. No task outside the 71 was resolved in 410 attempts.

The paper also reports one costly bug: a skill script indexed an empty directory because "the sandbox maps the repository to /workspace only inside shell commands".

### Evolving Rewards for RSI: little that transfers

Only the abstract was available. The study is not about agents. It evolves the reward formula that picks which self-generated samples Gemma 4 E2B trains on, for IFEval and GSM8K. Full genetic search scored 72.7% and 54.5%, which is **+1.5 and +0.2 points over a correctness-only baseline**, from one final selection with no variance reported. A behavioural signature found that 38 of 54 proposals selected the same training data as an earlier proposal, so they could be skipped without training ([Evolving Rewards](https://www.kaggle.com/w/125450); [RSI-evolve](https://github.com/Guo1012/RSI-evolve)).

The only transferable idea is the dedup itself. Before spending GPU time on a variant, check on cached traces whether it changes behaviour at all.

### Capability Without Reliability: re-sampling the decision is too late

Moreira rebuilt 13 failure contexts from a vanilla 31B agent. Each was token-identical to the logged prompt. He sampled 16 one-turn continuations at T=0.2 and 16 at T=1.0, judged by rules written before sampling and then checked blind. **Correct decisions: 0 of 208 at T=0.2 and 1 of 208 at T=1.0.** In 6 of the 13 points most samples repeated the exact losing call; repeats were 84/208 at T=0.2 and 77/208 at T=1.0 ([Capability Without Reliability](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/capability-without-reliability)).

Upstream, 112 of 121 first divergences between winning and losing sessions were model decisions. **Paralysis** (reading until the budget ran out) was the largest class at 54 of 121. Wrong fix was 31 and wrong place 11. **93% of losing sessions had displayed the lines the official fix modifies.**

On whole sessions, pairing two independent recorded attempts per task would add **+2.0 tasks per 37 with a perfect selector and +0.8 with a selector that does not use the official fix**. The author states that two full attempts do not fit the 31B budget, and "an in-session parallel variant we built ran into the shared call budget". Running the existing tests of the edited module flagged 19% of losing patches, 7% of winning patches and 20% of official fixes, so it is a weak verifier.

Instructions inserted at the decision turn failed. Placed in tool output they were treated as noise (0/8); in the system prompt 1/8 complied; in a user message 4/8, but all five compliant samples were rejected on blind reading. After a rejected tool call, **71% of retries repeated the identical call despite an explicit rule against it**. On hard tasks the issue's suggested fix or name diverged from the official fix in 23 of 34 cases. Given the location and the test contract up front, the agent solved 3 of 6 tasks it had never solved before.

### What Moves a Gemma 4 Coding Agent?: use checks, parser hazards and the noise model

Every test here was pre-registered, paired within task and judged first on the mechanism it targeted. **"No change beat the control beyond run-to-run noise", and optional skills and tools went almost unused**: a batch-read skill was used in 2 of 22 runs and the graph tools in 2 of 60. A prompt line "never repeat a failed call" made repeats rise from 0.50 to 1.87 per run, and solves fell from 14 to 11. Halving the 31B thinking budget cut run time to 0.94× with 14 vs 14 solves. Forcing a search-and-replace skill as E4B's only edit channel moved its failures into the call format: 25% of calls lost the skill name and empty patches rose from 7 to 17 ([What Moves](https://www.kaggle.com/w/124353)).

The parser findings are the most actionable in the eight papers:

- Under 1–3 character perturbations, the vLLM 0.19.1 gemma4 parser hung on **21.5% of skill calls with a list argument**, against 0.2% for a single string. The trigger is a `]` inside an unquoted list element. "One hang stalls every later request; in the scorer that would be a timed-out submission". The upstream fix is [vLLM PR #41991](https://github.com/vllm-project/vllm/pull/41991), merged May 8, 2026; whether the scorer has it is unknown.
- **44% of 31B `edit_file` calls were rejected** because the model closed a string with a backtick instead of the delimiter token, so one argument swallowed the next.

On localisation and fix size:

- 31B localises well: hit@5 is 0.91, against 0.71 for a directed grep. 91% of failed runs named a gold file, yet only 53% of failed patches edited one.
- 31B solves 77% of tasks whose reference fix is 10 lines or fewer, and 0 of 27 runs whose fix exceeds 80 lines.

The noise model fits a beta-binomial in which task identity explains 68% of outcome variance (ρ = 0.68). It gives **SD ≈ 1.7 tasks per 58-task reading (±3.3 at 95%)**. Separating a 2-task difference at 80% power needs about 12 readings per bundle. One E4B zip read 5 and then 0 of 58, which the author attributes to a probable scorer-side stall.

### Collapsed Code Embeddings: the shipped retrieval tools are broken, and fixing retrieval does not fix solves

Aksoy found the released 256-dimensional node embeddings nearly collapsed. Their effective rank is 2.7–6.4 and the median pairwise cosine is 0.81. Used the way `search_similar_code` uses them, they cut hit@5 from BM25's 0.422 to 0.198. About two-thirds of that loss comes from the tool's design, which ranks the neighbours of one name match instead of matching the issue text ([Collapsed Embeddings](https://www.kaggle.com/w/125797)).

A BM25 + gte-modernbert hybrid reached hit@5 0.53. Having Gemma 31B rerank the top 20 reached **hit@1 0.54**, against BM25's 0.17, at about 11 s per issue. The end-to-end tests are the decisive part:

- Retriever hints left 6 of 13 solved.
- **Oracle hints (the gold files stated as certain) left a 31B agent at 23 of 40, the same as without hints.** 11 of the 17 failures with hints had changed every gold file.

The hints did change behaviour. More runs made their first edit by call 10 (23 against 15–17), and runs that edited by call 10 resolved 76%, against 33–44% for later edits. The author flags that easier tasks are also localised earlier, so this is association, not cause. The paper's solvability filter (54 + 3 unsolvable tasks) agrees with LocBench-129 on 128 of 129 tasks.

### Two Old GPUs and a Glass Box: the noise is larger than any idea

Maciaszek captured every model call through a proxy, read failures on a dashboard and ran an automated "factory": about 880 test runs and 11,000 task runs in 47 days, on two RTX 3090s. His public score went from 7 to 14 of 58 after he switched to the public Budget-Fit base. But 10 of the 11 uploads that followed sat at 9–11 tasks, and identical bytes re-uploaded moved by 2, 2, 3 and 0 tasks ([Glass Box](https://www.kaggle.com/w/125981); [platform history](https://raw.githubusercontent.com/rathko/kaggle-glassbox/main/competitions/gemma4-swe-agent/data/platform-history.csv)).

His cheap screen ran 10 flaky tasks with a +1-solve bar. **It promoted 4 of 23 ideas, exactly what luck predicts (4.07). An unchanged version beat itself 20% of the time, and 0 of 5 cheap-stage positives were confirmed later.** About 14 baseline runs plus 14 idea runs are needed to keep false passes under 5% ([reproduction notes](https://raw.githubusercontent.com/rathko/kaggle-glassbox/main/competitions/gemma4-swe-agent/docs/paper-reproduction.md)).

His traces add three facts:

- About a third of task runs hit the call limit and only about 6% the time limit.
- Within a run, task time tracks output tokens (r = 0.97).
- The edit tool failed on 36% of calls, but a perfect fix would change "about one in 58" tasks, so he dropped the planned LoRA.

His families table reports that multi-agent pipelines "tied or lost to one agent" in every matched test, one at 2.4× the tokens. Verification gates, bounded reads, budget tweaks and an adapter (about 15% slower per call) were all null or worse.

The lesson he stresses is about instruments. For days his analysis read an empty patch field and "fixed" a problem that did not exist.

## Where the eight papers agree

### A plateau that interventions shuffle but do not raise

Six papers that tested the full agent measured a plateau. The numbers:

- ±1 solve across interventions on 113 tasks (Moving Failures);
- 17–20 of 46 across designs, with 14 tasks that every design solves and 22 that none does (Git History Gym);
- 20 vs 19 (Where to Edit?);
- "no change beat the control" (What Moves);
- 23 vs 23 with oracle hints (Collapsed Embeddings);
- most of about 180 ideas within noise (Glass Box).

Tasks are strongly bimodal: in Moreira's local benchmark, 6 of 37 were always solved, 6 sometimes and 25 never. A task that failed five times succeeded only 4.2% of the time on the next run ([Capability Without Reliability](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/capability-without-reliability)).

The interventions that "worked" moved tasks between failure classes. Edit pushes turned empties into wrong patches, verify gates and scouts turned wrong patches into empties, and forced skills turned edit failures into format failures. **Our own judge labels should be read the same way.** If a variant turns over-exploration into fix_incomplete at a constant solve count, it has not improved anything.

### Pipelines of specialised agents collapse into one solver

This is the clearest contradiction with v6. Git History Gym and Where to Edit? show that ADK sub-agents ignore instructions that withhold the goal, because the harness task message tells every agent to fix the issue. "Instructions that add a step are followed; instructions that withhold the goal are not, so pipelines of specialized agents collapse into one solver" ([Git History Gym](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/new-writeup-1792515810319)).

The other papers point the same way:

- Parallel scouts cost 2 solves under a call budget and tied under a time-only budget while taking 10% longer per task ([Moving Failures](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)).
- Glass Box's pipelines tied or lost in every matched test ([Glass Box](https://www.kaggle.com/w/125981)).
- Moreira's in-session parallel variant ran out of the shared call budget.
- Wrapping the solver as an AgentTool removed compaction (65 → 0) but resolved 18 vs 20 and overflowed the 32k context in 5 tasks.

No paper reports a pipeline that beat a single solver.

### Re-sampling from the same context repeats the same mistake

Moreira's 0/208 and 1/208 is the direct test. The diversity that matters comes from early in the trajectory: which traceback line the first thought copied, whether a grep listed the right file first, or whether a read window stopped 19 lines short of the faulty function. It does not come from the decision turn.

Git History Gym shows the flip side. Patches that independent runs agree on are right 75% of the time, so agreement is informative, but only between independent trajectories. Picking the best of three near-identical runs would gain about 25%, but that is an oracle number ([Git History Gym](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/new-writeup-1792515810319)). Moving Failures names "more attempts with selection" as one of only two ways to raise the ceiling. It also notes that "Agentless and Co-PatcheR rely on sampling budgets we do not have."

**v6's two fixers read the same analysis and differ only by a "minimal" vs "broad" instruction.** That is late diversification, the kind the replay study found ineffective. The selector's signals, a repro test plus a P2P baseline, are the weak verifier that flagged 19% of losers and 7% of winners.

### Localisation is good enough; repair and scope are what fail

Four papers converge here:

- Better localisation did not raise resolution (Where to Edit?, Collapsed Embeddings).
- Losing sessions had already seen the fix region 93% of the time (Capability Without Reliability).
- 31B's hit@5 is 0.91 (What Moves).
- Wrong location is only 14% of wrong patches (Moving Failures).

The failures that remain are repair and scope:

- unstated requirements, 49% of wrong patches;
- wrong prescriptions in the issue, 23 of 34 hard tasks;
- multi-file fixes, which resolve 26% against 57% for one-file fixes;
- large fixes: 0/9 and 0/27 above 80 lines.

Our dev24 labels say the same: fix_incomplete 3, misread spec 2 and wrong detail 1, against a single wrong-file failure. Over-exploration (4) corresponds to Moreira's paralysis and Where to Edit?'s "ran out of time before any edit". **The playground's `check_locations` stage measures the part that is already working.**

### Being shown things works only for reads; instructions rarely work

The behavioural pattern holds across papers:

- Gemma takes the next read the harness hands it (70%) but rarely acts on edit pushes (0–9%).
- Optional tools go unused: 2/46 probe, 2/22 batch-read, 2/60 graph tools, grep chosen first in 8/10 tasks.
- "Never do X" lines backfire (repeats up from 0.50 to 1.87; 71% identical retries).
- A fixed first step is adopted (37/40).

The way to change behaviour is to make the step part of the control flow and put its output in context.

### Budgets, thinking and LoRA: settled questions

Thinking must stay on: turning it off halved resolution in two papers. The size of the budget barely matters (halved: 14 vs 14; 2,048 vs 4,096: no change). On the platform, the call limit binds more often than the clock (about 32% vs 6% of runs). Wall time follows output tokens, and prompt length is "nearly free thanks to prefix caching" ([Git History Gym](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/new-writeup-1792515810319)).

Every LoRA attempt in four papers hurt or tied the base, and adapters slowed each call by about 15–29%. The 12B and E4B models are far behind 31B: 12B scored 3/58, and E4B solved 0 of 16 local tasks on which 31B averages 7.7.

### The leaderboard cannot rank our bundles

The estimates of same-bundle spread agree:

| Source | Same-bundle spread |
|---|---|
| Glass Box | SD 1.46 tasks |
| What Moves | SD 1.69 tasks |
| Capability Without Reliability | SD 1.9 tasks |
| Git History Gym | identical files scored 7–13 of 58 |
| Moving Failures | 0.12–0.24 for essentially the same bundle |

Kaggle shows each team's best reading. "For an agent with a true rate of 0.13, the best of 8 submissions averages 11.3 tasks (about 0.19) and reaches 14 (0.24) one time in ten" ([Moving Failures](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)). Our v2 0.15 against v3 0.13 is 9 vs 8 tasks, a 1-task difference inside one SD.

## Where they disagree, and what remains unknown

The papers disagree in four places, and none of the disagreements is settled.

**Does shown information help?** Moving Failures found that shown tests did not help but shown experiment outcomes did (3.4% → 35%). Capability Without Reliability found that the model sees the fix region 93% of the time and still errs. It also found that facts inserted into tool output were treated as noise. The reconciliation the evidence supports is a difference in kind. Static facts (tests, file names, co-change hints, locations) do not change decisions. Dynamic evidence that contradicts the model's current belief can: an experiment that prints mismatches between expected and actual behaviour, or a test contract given at the start (3 of 6 never-solved tasks solved). Nobody has tested a harness-forced, judgement-free experiment step in a real submission. Moving Failures' probe was optional and went unused.

**Is localisation really solved?** What Moves reports that only 53% of failed 31B patches touched a gold file. Git History Gym attributes 55 of 193 practice failures to "changed other files" and 43 to "changed only some of the needed files". That looks like localisation failure. The other papers say the right file is read but the edit goes elsewhere or covers too little. The disagreement is about where to edit and how many places, not which file to read. Better retrieval does not address it. A sibling or occurrence sweep might.

**Does a higher hidden call cap help?** It helped on 66 held-out tasks (33 vs 23, p = 0.013). The leaderboard went the other way (9 vs 14), which is within leaderboard noise. Glass Box's call-budget raise from 40 to 64 was null. The held-out result is the better evidence, but it comes from one run per bundle under a 12-minute cap.

**Do custom tools beat stock tools?** Moving Failures' scripts beat a stock-tools agent 46 vs 40 locally (not significant) and tied 34:34 on unseen repositories. With a strong model, stock tools did better (75 vs 67). Glass Box's 15 edit-tool variants were all null or worse. Custom scripts are a defence against format failures, not a source of solves.

Two unknowns bear directly on us. First, whether the hidden scorer's sandbox has the test dependencies the public sandbox lacks. The census authors warn "the hidden scorer may be provisioned differently" ([Where to Edit?](https://www.kaggle.com/w/119938)). Second, whether the scorer's vLLM 0.19.1 includes the parser-hang fix.

## What this means for our plan and the two pending submissions

### The staged-pipeline plan needs three corrections

Our planned Agentless / K Prize-style pipeline has four stages: gating reproduction tests, localisation, several SEARCH/REPLACE candidates, and test-based selection. The write-ups argue against three of its assumptions.

The first assumption is that stages can be separate agents. **They should be fixed steps of one solver.** Implement them as scripts the solver must call in order, or as a SequentialAgent whose earlier stages run deterministic scripts and hand their output to the solver, with no LLM agent told to "edit nothing". v6's analyst prompt says "You never edit /workspace" but gives it `run_command`. By Git History Gym's 16–35 of 40, some analysts will edit anyway. The selector's reset could then silently discard or tangle those edits.

The second assumption is that several candidates from one analysis raise the ceiling. The replay evidence says they will mostly coincide or be uniformly wrong. Two full independent attempts do not fit the 31B budget. If we keep a second candidate at all, it has to diverge before exploration, starting with a different first framing or search. Even then the evidence ceiling is +0.8 tasks per 37 with a realistic selector.

The third assumption is that localisation is the stage to improve and score. It is the stage that already works. Budget the playground's effort toward `check_fix` and toward what the tests-first stage actually produces. The open question is whether the repro test fails for the stated reason and whether its outcome changes the edit. CoHarden-style results from the earlier review point the same way: a lax repro that also passes wrong fixes adds nothing, and only a rigorous one helps.

The tests-first idea itself is in a mixed state. Shown tests did not help (Moving Failures v27, 46 vs 45). An existing-test context helper plus probe lost (28 vs 33, p = 0.23) and hit the scorer's time limit ([Git History Gym](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/new-writeup-1792515810319)). Our v5 solved 1 of 18 on E4B. The supportive evidence is indirect: experiment outcomes from a strong model, and a test contract given at the start. **Keep the repro stage only as a soft, forced, time-boxed step whose printed outcome the solver sees. Judge it by a use check and by whether failing-for-the-right-reason repros correlate with solves, not by the solve count on 24 tasks.**

There is also a measurement trap in our own setup. Our playground notes record that only 9 of 24 dev24 tasks are gradable in the Kaggle harness venv. Five dev24 tasks (4 Requests, 1 HTTPX) are unsolvable in the official sandbox, and many FastAPI tasks need `inline_snapshot` or `dirty_equals` there. On those tasks, any agent-side test run inside a Kaggle debug or playground session hits import errors. So repro and P2P stages look worse on Kaggle than they would on a hidden task whose environment was curated to run its tests. Our local Docker re-grade (123/129 calibrated) is sound for grading, but it does not fix what the agent saw during the run.

### How to read v4c and v6 when they land

**v4c.** If it scores, the 95% band of a single reading is about ±3.3 tasks. Any result from about 0.10 to 0.21 is compatible with v2/v3-level skill, and even 0.24 has happened by luck for a bundle with a true rate near 0.17 ([What Moves](https://www.kaggle.com/w/124353)). Do not promote or demote on it.

If it fails with a time-limit error, the mean is unlikely to be the cause. 262 s × 120 is 8.7 h, and Git History Gym's public recipe fit at 296 s/task. Three causes are more likely:

- **The tail.** Hidden tasks come from unseen repos, which ran slower in Moving Failures' measurements (median 337 s against 282–306 s on the public tasks). Our 6-minute cap × 120 is exactly 12 h, with no margin for setup and hidden-test grading.
- **A parser stall.** One hang stalls every later request.
- **Long hidden-test runs.** `timeout_seconds: 240` also bounds the hidden tests.

The leaderboard cannot tell these apart, so the fix is structural: a cap where cap × 120 plus overhead stays under 12 h, and parser-safe argument shapes.

**v6.** The write-ups predict a tie or a loss against a single solver, at higher token cost (Glass Box measured one pipeline at 2.4×) and with timing untested on 31B. A score inside the band says nothing about the pipeline. A timeout most likely comes from the pipeline. A score below the band would be consistent with all three collapse mechanisms: a goal-withholding analyst, a shared call budget and coinciding candidates.

**v6b** has a better chance of finishing. But its 4-minute cap leaves the analyst about 108 s (45%) for reproduction and localisation. That risks the "ran out of time before any edit" failure, which accounted for 9 of 33 tasks even with good localisation in Where to Edit?.

With about 12 submission days left and one reading per day, the leaderboard can give at most one or two readings per bundle, against the 12 that What Moves says are needed. **Choose the two finals on local paired evidence and on a guaranteed time fit.**

## Ranked ideas to port, what to stop, and what to check

Expected gains are in hidden-set tasks out of about 120. They are our estimates from the write-ups' evidence, and every gain below about 3 tasks is unmeasurable on the leaderboard. The top two rows protect against a zero score. That outweighs any plausible upside.

| Rank | Idea (source) | Expected gain | Effort | Risk |
|---|---|---|---|---|
| 1 | **Guaranteed time fit.** Per-task cap of 4.5–5 min (5 × 120 = 10 h, leaving 2 h for setup and grading). Keep 40 calls as a hidden hard cap but announce fewer in the prompt (Git History Gym v25). | Avoids a 0 from timeout. Time-limit deaths were only about 6% of runs (Glass Box), and more time never added solves (Moving Failures, Capability Without Reliability). | Low: eval_config plus prompt budget lines | Low: costs at most about 1 task |
| 2 | **Parser-safe call shapes.** Fuzz our `run_skill_script` calls with list `args` through vLLM 0.19.1's gemma4 parser if it is in the harness venv. Prefer one flat string or a dict of plain strings (Moving Failures' prompt passes `args` as an object). Never put `[`/`]`-bearing text in list elements. Keep edits flowing through a file plus an apply script instead of multi-string `edit_file` (What Moves, Glass Box). | Avoids a stalled submission. Recovers roughly 1/58 from delimiter slips. | Low–medium | Low; check that ADK accepts the chosen arg shape |
| 3 | **One solver with fixed first steps.** Build on v4c. Make "run the issue's example through the public entry point" and the locate/outline call mandatory scripted steps whose output enters context. Remove the analyst/fixer/selector split (Git History Gym, Where to Edit?). | 0 to +2; mainly removes v6's collapse and time risks | Medium (v4c exists) | Low |
| 4 | **Harness-run, judgement-free experiments.** After the edit, a script runs the repro and a small sweep of inputs around the issue's example, old vs new code, and prints every mismatch. It is part of the control flow, not an optional tool (Moving Failures F4/F5; Capability Without Reliability's "turn facts into consequences"). | Unproven; the only lever with a large signal (3.4% → 35% when experiment results were present) | Medium | Medium: time cost, and the model may ignore output that does not contradict its belief |
| 5 | **Unstated-requirement guidance in the prompt** (Moving Failures' system prompt). Match names and messages from the statement character for character. Read one existing test of the code and mirror its exception types and message format. Copy the nearest similar feature when the issue is silent. Check that any name the issue suggests exists in the repo before using it. | Small (+0–2); targets the 49% class and our misread-spec labels | Trivial | Low, but word it as steps to take, not "never" rules |
| 6 | **Compaction-proof state line.** Have our helper scripts print a ≤250-char `MEMO:` line (target file and lines, last repro verdict, patch state) once the estimated prompt passes about 12.5k tokens. Refit the token estimator on our own traces (Moving Failures repo). | Small; protects the 38/40 tasks that get compacted | Low–medium | Low |
| 7 | **Bounded test output** in our scripts: last 25 lines, `--tb=short`, library frames collapsed, "same output as call N" deduplication (Moving Failures `run.py`). | Small; saves output tokens, which drive wall time | Low | Low (Glass Box found bounded reads null) |
| 8 | **Stdlib `ast` + BM25 shortlist** with an importable-package prior as the first call (Where to Edit?, Collapsed Embeddings). Resolve the repo root robustly. | Time to first edit only; no solve gain expected | Low–medium | Low |
| 9 | **Behavioural dedup before GPU runs.** Check on cached traces or a probe session that a variant actually changes behaviour (Evolving Rewards, Glass Box's "size it"). | Saves quota, not tasks | Low | None |

**What to stop doing.** Stop building multi-agent pipelines that split analysis, fixing and selection across LLM agents, and stop telling any sub-agent to "edit nothing". Stop generating several candidates from one shared context or expecting temperature to diversify them. Stop planning on two independent full attempts per task, which the 31B budget cannot hold. Stop using "existing tests pass" as the main selector. Stop investing in localisation recall as the target metric. Stop adding "never do X" prompt lines, review or verify gates, edit-now pushes and optional tools without a use check. Stop tuning thinking budget or temperature for solves; a thinking cut is a time saver at best. Leave LoRA, the graph and embedding tools, and the 12B/E4B models out. Do not choose final submissions from leaderboard readings.

**What to check in our evaluation.** The checks below are listed in order of priority.

| Check | Why | Source |
|---|---|---|
| Mark each dev24 / probe-8 task as solvable or unsolvable in the Kaggle sandbox, and report Kaggle-side stage scores on solvable tasks only. Cross-check our `full_v1` calibration against the 71-task census. | 5 of 24 dev24 tasks (Requests, HTTPX) cannot pass in the Kaggle sandbox, and agent-side tests break on many FastAPI tasks | [Where to Edit?](https://www.kaggle.com/w/119938), [Collapsed Embeddings](https://www.kaggle.com/w/125797) |
| Treat any dev24 difference under about 4 tasks as noise. With W6's formula at ρ ≈ 0.68 and p ≈ 0.46, one 24-task run has SD ≈ 1.4 tasks and a difference of two runs SD ≈ 2. Report always/sometimes/never classes from k ≥ 3 runs. | 30 tasks × 2 runs detect +2/30 only 24% of the time | [What Moves](https://www.kaggle.com/w/124353), [Capability Without Reliability](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/capability-without-reliability) |
| A/A-calibrate probe-8 before trusting it. Run the same bundle 3+ times in one session and count how often it "beats" itself by our promotion bar. | A 10-task screen with a +1 bar passed exactly as many ideas as luck predicts | [Glass Box](https://www.kaggle.com/w/125981) |
| Add a use check to every variant's NOTES.md and to `analyze_run.py`: did each step skill or script fire, did the analyst modify /workspace, how similar were the two fixers' candidates? | A null on an unused change says nothing | [What Moves](https://www.kaggle.com/w/124353) |
| Add parser-level labels to the judge codebook (delimiter slip / missing `old_string`, lost nested args, stall) and a deterministic count of rejected edit calls. | 44% of 31B edit calls were rejected for format in one study; the judge could mislabel these as fix_incomplete | [What Moves](https://www.kaggle.com/w/124353) |
| Log per-call latency and flag any gap above about 60 s in Kaggle runs. | A single parser hang stalls the whole run | [What Moves](https://www.kaggle.com/w/124353) |
| Report how each task ended (call limit, time limit, natural stop), output tokens per task, time to first edit, and whether the failing trace displayed the gold lines ("exposure vs use"). | The call limit binds more than the clock; output tokens drive time | [Glass Box](https://www.kaggle.com/w/125981), [Capability Without Reliability](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/capability-without-reliability) |
| Pre-register the pass bar and number of repeats in NOTES.md before each run, and test that the analyzer and judge read a non-empty patch field. | Frozen bars and checked instruments prevent self-deception | [Glass Box](https://www.kaggle.com/w/125981) |
| Consider Git History Gym (366 tasks; Jinja + Typer 66 held out) as a larger local set after checking repo overlap with OOD-45. Rich and FastAPI overlap our dev repos. | ±5 points CI vs ±14 on 46 tasks | [Git History Gym](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/new-writeup-1792515810319) |

## Conclusion

The eight papers change what "progress" can mean before Dec 2. Nobody in this cohort, including teams with 11,000 task runs, 30+ versions or pre-registered A/B tests, found a change that measurably raised 31B solves. The competition's public top scores are consistent with selection among noisy readings. So for us, expected value comes mainly from not losing a submission: a guaranteed time fit, parser-safe calls, and a single solver whose behaviour we have measured. v4c is closer to that than v6.

The one hypothesis these papers leave open is the right place for remaining GPU time: whether forcing the harness to run experiments and print contradicting evidence changes Gemma's edits. Moving Failures saw the effect only through a strong model's exploration, and Moreira saw facts ignored when merely shown. The test is cheap to run in our playground. Force the step and log its use. Then compare edits on paired tasks where the experiment showed a mismatch against tasks where it did not. Judge it on that mechanism rather than on a 24-task solve count.
