# Prompt- and config-level tricks from the Gemma 4 Developer Agent paper-track write-ups

Scope and source notes.
- The Kaggle writeups listing (https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups) and each writeup page are rendered with JavaScript. WebFetch returned only the page title, so I could not read the listing or any new writeup page directly. New write-ups were found through web search and read through their **public GitHub/Zenodo/arXiv companion pages**. Numbers for those come from the authors' READMEs or paper files, not from the Kaggle page itself.
- The 8 write-ups already reviewed are cited by their Kaggle URLs, as recorded in the earlier notes under `experiments/literature_review/research_notes/Gold medal Gemma agent writeups/`. Those notes were built from the user's pasted raw texts, which I did not copy here.
- Short names used below: MF = Moving Failures Around (lspecian); GHG = Git History as a Gym; WTE = Where to Edit?; CWR = Capability Without Reliability; WMA = What Moves a Gemma 4 Coding Agent?; CCE = Collapsed Code Embeddings; GB = Two Old GPUs and a Glass Box.
- "Declarative?" asks whether we could ship the trick in our bundle using only agent.yaml, prompts/system.md, configs/sampling.yaml, eval_config.yaml or a skill script.

## (a) Which other paper-track write-ups exist beyond the 8 already covered, and what did they measure?

### Takeaway
I found 10 more paper-track entries. Five carry measured numbers that matter for our agent.
- **Aeterna/Zavdi:** 150 tasks with paired runs. Clock warnings and a thinking cap of 1,024 raised the share of explicit submits but not the solve rate.
- **"Same Tasks, Same Ceiling":** a 384-token thinking cap, heredoc edits and a fresh-context reviewer. The reviewer gained locally and lost on the leaderboard.
- **yosh95:** up to 34.6% of calls were lost to identical-call loops, and doubling the budget gave 11/11/11.
- **Haresh276:** an edit-plan checkpoint went from 29 to 32 (n.s.), and 10 minutes did no better than 6.
- **Toeda:** scaffolding helped E4B only.

All of them repeat the main finding of the first 8: process metrics move and solves do not.

### Cited Findings
- **"When Better Agent Behavior Does Not Improve Accuracy"** (Kaggle slug `from-local-validation-to-live-evaluation`), Moran Zavdi.
  - Setup: 31B, a virtual clock of 420 s per episode, 28 tool calls, 80 turns, a 4,096-token thinking baseline and 1,350 paired episodes.
  - Clock-guard P2_A injected virtual-clock warnings at 330 s and 375 s, prompting the model to finalise and call `submit_patch`. Working-tree pass (WT) went from 48 to 50 of 150. Strict (explicit submit) pass went from 22 to 35 of 150, a gain of +8.7 pp with a CI excluding 0.
  - Test-gate P2_B intercepted the first `submit_patch` if pytest had not run since the last edit. It scored WT 48/150 and strict 31/150, below P2_A.
  - — [Writeup](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/from-local-validation-to-live-evaluation); [PAPER.md](https://raw.githubusercontent.com/Aeterna-Data-AI-ML-Research/Kaggle-Gemma-4-Developer-Agent-Competition/main/PAPER.md)
- Same study, Think-1024 (thinking 4,096 → 1,024, nothing else changed): WT 48 vs 48 of 150, with a paired 95% CI of [−6.0, +5.3]. Strict pass rose from 22 to 28. Submitted endings rose from 34 to 45. Time-budget endings fell from 85 to 77. Episodes with a thought over 1,024 tokens fell from 63 to 3. — [PAPER.md](https://raw.githubusercontent.com/Aeterna-Data-AI-ML-Research/Kaggle-Gemma-4-Developer-Agent-Competition/main/PAPER.md)
- Same study, the "fatal turn":
  - The median fatal turn began with 67 s left. It generated about 1,580 tokens, about 74% of them reasoning, and ended in a tool call that could not run before the clock expired.
  - Of 52 empty-diff timeouts, 47 had `read_file`'d a gold file and 46 never attempted an edit.
  - On mixed-outcome tasks, passing rollouts edited about 59 s earlier, used about 91 fewer completion tokens per turn, and had a >1,500-token turn in 37/129 cases versus 71/117 for failing rollouts.
  - Oracle pass@6 was 66/150 (44%), against 45–48 for a single run.
  - — [PAPER.md](https://raw.githubusercontent.com/Aeterna-Data-AI-ML-Research/Kaggle-Gemma-4-Developer-Agent-Competition/main/PAPER.md)
- **"Same Tasks, Same Ceiling: What We Learned Trying to Teach Gemma 4 to Fix Bugs in Five Minutes"** (Muhammad-Dabeer-23 repo; no Kaggle URL on the page).
  - Setup: 31B on 4×L4, about 31 tok/s, about 27 model calls per task.
  - Tools: `run_command`, `read_file`, `submit_patch` and 2 graph tools. "`edit_file` and `write_file` were dropped after about a third of their calls arrived malformed". Edits were done with a Python heredoc that checks the replaced text appears exactly once. The prompt asks for a first edit within 8 tool calls.
  - Results on 50 local tasks:

    | Condition | Solved |
    |---|---|
    | Base single agent | 12 |
    | "Stricter prompts" (40-task subset) | 11 |
    | Thinking cap 384 | 11 |
    | Thinking cap 1,024 | 10 |
    | Thinking off | 7 |
    | Fixer → fresh-context reviewer | 14 and 13 |

  - The stricter prompts lowered the post-edit verification rate from 48% to 43%.
  - The 384-token cap cut time-outs from 19 to 15. "Responses over 400 tokens used 65% of agent time, and 79% of those tokens were reasoning."
  - The reviewer pipeline did not transfer: public LB mean 0.133 against 0.158 for the single agent.
  - — [paper_writeup.md](https://raw.githubusercontent.com/Muhammad-Dabeer-23/gemma4-agent-paper/main/docs/paper_writeup.md)
- Same write-up, failures (118 failed runs) and hints:
  - Right files edited but the fix wrong or incomplete: 52%.
  - Some right files edited, the fix needed more: 19%.
  - Only wrong files edited: 15%.
  - Nothing edited: 12%.
  - Solved tasks had a median of 4 changed lines. Unsolved tasks had 15 lines over 2.4 files.
  - Hints naming the files and functions solved 2 of 33 never-solved tasks. "In 28 of 31 failures, the agent edited exactly the files pointed to but still got the fix wrong."
  - — [paper_writeup.md](https://raw.githubusercontent.com/Muhammad-Dabeer-23/gemma4-agent-paper/main/docs/paper_writeup.md)
- Same write-up, pipeline mechanics:
  - "The harness ends the task as soon as any agent calls `submit_patch`". With the tool still present on the fixer, the reviewer ran on only 1 of 50 tasks.
  - The reviewer uses `include_contents: none` and gets the issue through the `problem_description` session variable. It runs `git diff`, then the issue's example and the module's tests "in one command", then submits or repairs.
  - — [paper_writeup.md](https://raw.githubusercontent.com/Muhammad-Dabeer-23/gemma4-agent-paper/main/docs/paper_writeup.md)
- **"Every Tool Call Is a Token You Cannot Buy Back"** (yosh95).
  - Setup: 31B INT4, run on a CPU host.
  - 20 of 55 tasks had an identical-call chain of at least 10. The longest chain was 74 calls. Up to 34.6% of all calls in a failing configuration were inside one chain of byte-identical calls.
  - Widening the budget from 5 to 10 min and from 100 to 200 calls gave 11/11/11 on the same 18 tasks.
  - Single vs delegated agent: 12/18 vs 6/18 (McNemar p = 0.070).
  - Failing tasks used 81% of total time.
  - Local 34.5% corresponded to about 6.9% hidden.
  - No cause or fix for the loops is given on the page.
  - — [repo](https://github.com/yosh95/g4-developer-agent-paper)
- **"Where the Fix Lives: Code-Graph Structure and the Triage Gap for Local Agents"** (Haresh G.).
  - Setup: 31B on Kaggle 4×L4 with a 6 min default budget.
  - Gemma finds a fix file in 92% of runs, at a median of 12 s, and this predicts nothing (AUC 0.44).
  - The first source edit predicts success (AUC 0.81). At 180 s, runs that have edited solve 49%, against 13% for runs that have not.
  - An edit-plan checkpoint in the prompt went from 29 to 32 of 102 (p = 0.375).
  - Ten minutes instead of six gave 30, and the author concludes "more minutes do not help".
  - — [repo](https://github.com/Haresh276/where-the-fix-lives)
- **"Scaffolding Helps the Smallest Gemma 4 Agent, Not the Larger Ones"** (Taiko Toeda).
  - Design: E4B, 12B and 26B-A4B, 2 scaffold levels × 5 seeds × 104 tasks, 3,120 confirmatory runs.
  - The minimal level is a "two-sentence instruction and six workspace tools". The maximal level is a nine-rule instruction plus graph tools plus an analyzer sub-agent.
  - E4B went from 10.0% to 15.4% (95% CI +2.3 to +8.8 pp). For 12B and 26B-A4B the 90% CIs lay within ±5 pp.
  - 31B was not tested.
  - — [Zenodo](https://zenodo.org/records/23834104)
- **"Contain, Conform, Compare"** (Nguyen Minh Thang, arXiv 2611.16485).
  - Six 31B configurations solved 37–44 of 70 tasks, with no pairwise difference.
  - A pre-registered five-arm prompt experiment (231 tasks, 4,620 jobs) detected no E4B solve change from 4 prompt divergences. The largest estimate was −2.1 pp (95% −4.4 to +0.4).
  - An unchanged baseline rerun moved 1.17 pp. 65% of tasks were solved in none of 8 runs.
  - Serving speed on 4×L4: 31B decodes 38.1 tok/s and E4B 105.8 tok/s.
  - Prompts are withheld.
  - — [arXiv](https://arxiv.org/abs/2611.16485)
- **"Tool Calls, Stop Tokens and Missing Issue Text: Gemma 4 as a Coding Agent"** (Shawn Baako). It publishes `prompts/measured_rules.md`:
  - "Go straight to the code": grep, then a ranged `read_file` of about 40 lines around the hit.
  - "`read_file` without a range returns only the first 150 lines".
  - Literal edit text with no backticks, `\"` or `\n`. Otherwise the call is dropped with "mandatory input parameters are not present". After that error, do not resend the same call; fall back to a `python3 - <<'EOF'` str.replace script.
  - First-edit deadline: "by about the 15th tool call or 3 minutes ... An uncommitted investigation scores zero."
  - Reproduce-before-edit only when the statement is just a PR title. Measured: "3 of 4 fixes guessed from such two-word titles fail the hidden tests". It uses 2–3 calls, `timeout 20 python3 /tmp/repro.py`, and "make the best edit anyway" if not reproduced in 3.
  - Read-the-tests (v5): at most 4 calls, through `get_code_neighbors` or grep in tests.
  - The README gives no solve-rate effects for these rules. Adapters are unreleased because "none improved the solve rate".
  - — [measured_rules.md](https://raw.githubusercontent.com/shawnbaako/gemma4-agent-failure-analysis/main/prompts/measured_rules.md); [repo](https://github.com/shawnbaako/gemma4-agent-failure-analysis)
- **"TopoSWE: Code-Graph Localization & Verification Gates for Gemma 4 SWE Agents"**.
  - It claims 31B rises from 29.0% to 48.3% on SWE-bench Lite (N=300). Each step adds: PPR localisation plus context folding 41.0%, a syntax/scope gate 44.7%, DPO 48.3%.
  - It claims context fell from 24.6k to 5.9k mean tokens and syntax errors from 16.4% to 1.4%.
  - It also mentions a "Gemma 4 9B" model, which is not a Gemma 4 size, and gives no seeds and no run protocol.
  - — [Writeup](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/toposwe-code-graph-gemma-4-swe-agents); [repo](https://github.com/Ritabanm/gemma-4-developer-agent-paper)
- **draculess99 E2B pilot** (Kaggle slug `new-writeup-1794174818596`).
  - Setup: E2B, 12 QuixBugs programs, tools `read_file`, `replace_in_file` and `submit`.
  - Harness-run tests (after every edit, failure count plus the last ≤8 lines) solved 1/12, against 0/12 without them (p = 1.0). Format errors went from 5 to 0.
  - 41 of 46 rejected edits were "old matched 0 times", and 39 of those 41 were whitespace-only mismatches.
  - Test output containing memory addresses changed the first prompt between runs.
  - — [repo](https://github.com/draculess99/Gemma4-Coding-Agent-Research)
- **"What a Local Screen Could Not Tell Us"** (rodriguescarson): "a 74-task local screen ... did not rank our configurations' hidden scores". The README gives no numbers. — [Writeup](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/what-a-local-screen-could-not-tell-us-about-a-smal); [repo](https://github.com/rodriguescarson/gemma-swe-agent)
- Other entries found but not read, all of which appear localisation- or graph-focused:
  - "When count: 0 Means Not Indexed" ([repo](https://github.com/earthmaker/count-zero-not-indexed))
  - "What a Code Search Index Cannot See" ([repo](https://github.com/pupa3066/gemma4-agent-track-blind-spots))
  - "Jev-Guided Graph Retrieval", "Missing edges", "AutoFix" (listing titles seen in search snippets of the [writeups page](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups))
  - nazarcoder123 ([repo](https://github.com/nazarcoder123/Google---The-Gemma-4-Developer-Agent-Paper-Track-Kaggle-))

### Inferences
- **TopoSWE is suspect and should not be relied on.** It uses a non-existent 9B size, runs online-style on SWE-bench Lite, reports no variance, and claims large single-run gains that conflict with every competition-harness study.
- **Aeterna's P2_A is the most directly portable new idea.** Injected time warnings raise explicit submits. Our harness grades the working tree even without `submit_patch`, so this matters mainly for strict-submit metrics and for not losing a pending edit. That last point is a real benefit when the fatal turn is a long thought near the deadline.

### Gaps
- I could not read any Kaggle writeup page or the listing, so the full set of paper-track entries is unknown. Search snippets mention more titles than I could reach. Some entries, such as the one lifting 31B from 18% to 44% seen in a search snippet, could not be identified.
- The Zavdi paper does not give the exact injected warning text.

## Theme 1: budgeting tool calls and time (soft limits, phase plans, finish rules, fast exit, budget/time messages, footers)

### Takeaway
**Prompt-only pacing rules are mostly ignored by 31B.** "Edit by call N", "check the clock" and "don't repeat" changed nothing or backfired.

What does change behaviour is information placed in the model's context:
- a footer or budget line inside tool results;
- harness-injected clock warnings (+8.7 pp explicit submits, with no change in solves);
- a hidden hard cap set above the announced cap (+10 tasks on a held-out set, but negative on the leaderboard);
- capping thinking. Thinking budgets of 384–1,024 cut long fatal turns and timeouts at no cost to solves. Thinking off is always harmful.

### Cited Findings
- Prompt pacing rules ignored: "Rules to edit by a given call, to check the clock or to think more did not change the measured behaviour." After a rejected call, 440 of 621 retries (71%) repeated it "despite an explicit rule". — [CWR](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/capability-without-reliability)
- A "never repeat a failed call" prompt line on 31B raised repeated calls from 0.50 to 1.87 per run, and solves went from 14 to 11. — [WMA](https://www.kaggle.com/w/124353)
- An edit-plan checkpoint prompt went from 29 to 32 of 102 (p = 0.375). Ten minutes did no better than six (30 solves). — [Where the Fix Lives](https://github.com/Haresh276/where-the-fix-lives)
- Harness clock warnings at 330 s and 375 s of 420 s: strict submits went from 22 to 35 of 150 and WT from 48 to 50 of 150. — [Zavdi PAPER.md](https://raw.githubusercontent.com/Aeterna-Data-AI-ML-Research/Kaggle-Gemma-4-Developer-Agent-Competition/main/PAPER.md)
- MF footer, built by `flow.py`:
  - Progress is `max(elapsed/460 s, calls/24)` under a 28-call cap.
  - From 0.5 with no edit, the footer says "edit your best candidate now" with a pre-filled edit. From 0.8 it says check_patch, then submit.
  - The footer is at most 3 lines, each at most 480 chars, with no JSON and no arrays.
  - Example: `BUDGET: call 11 of 40 | 1m56s of 3m40s used | edit now`.
  - "The harness never shows budget warnings on run_skill_script results, so the flow engine is the agent's only clock."
  - "When it fires matters a lot: too early gives premature, wrong submits; too late gives empty patches."
  - Edit suggestions were followed 0–9% of the time and read suggestions 70%.
  - — [MF repo](https://github.com/lspecian/gemma4-moving-failures); [MF](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)
- MF budget interventions: "time-only budget + verify gate" changed pass from 43 to 43, wrong from 55 to 41 and empty from 15 to 29. Interventions moved up to 14 of 113 tasks between wrong and empty, with solves within ±1. — [MF](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)
- Hidden cap trick: "the hard call cap is raised to 40 while the prompt still announces 28, so only the cut-off tasks get more room". On the held-out set it scored 33 vs 23 (p = 0.013); on the leaderboard 9 vs 14.
- Budget arithmetic: the public recipe (28 calls, 8 min) averages 296 s/task, against the 360 s allowed. 21 of 46 tasks ran out of budget, and only 2 of those were resolved. "Reading and searching take two thirds of the counted calls."
- Step cost: "0.29 s plus 3.04 s per 100 output tokens; prompt length is nearly free thanks to prefix caching."
- Calls vs time: a public ablation found that 25 instead of 50 calls cost 14 of 129 tasks.
- Sources for the three items above: [GHG](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/new-writeup-1792515810319)
- "About a third of task runs hit the call limit, and only about 6% hit the time limit". Call-limit share 26–36%, time-limit share 2.8–9.2%.
- Budget-Fit +5/+10/+12% was null, and +20% (34 calls, 9.6 min) was refuted. Calls 40 → 64 and time 240 → 300 s were null.
- Task time tracks output tokens: r = 0.97 within a run.
- Sources for the three items above: [GB](https://www.kaggle.com/w/125981)
- Thinking caps:
  - 384 vs 1,024 solved 11 vs 10, and timeouts went from 19 to 15. Thinking off solved 7, "with 15 tasks exhausting tool calls and 20 ending with no edit" ([Same Tasks](https://raw.githubusercontent.com/Muhammad-Dabeer-23/gemma4-agent-paper/main/docs/paper_writeup.md)).
  - Halving thinking: run time 0.94×, solves 14 vs 14 ([WMA](https://www.kaggle.com/w/124353)).
  - A hard 512 cap: "stuck edit turns 17/105 -> 1/105" ([MF sampling.yaml](https://github.com/lspecian/gemma4-moving-failures)).
  - Thinking off halves resolution: 4 vs 8 of 23, and 23 vs 48 of 129 ([GHG](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/new-writeup-1792515810319)).
- Early-edit correlation (observational, not causal):
  - Runs first editing by call 10 resolved 76%; later first edits resolved 33–44% ([CCE](https://www.kaggle.com/w/125797)).
  - Edited by 180 s: 49% vs 13% ([Where the Fix Lives](https://github.com/Haresh276/where-the-fix-lives)).
  - Paralysis was the largest first-divergence class: 54/121, 37 by the call budget and 17 by the clock ([CWR](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/capability-without-reliability)).
- Identical-call loops: up to 34.6% of calls, and the longest chain was 74 calls ([yosh95](https://github.com/yosh95/g4-developer-agent-paper)). With thinking off, one agent repeated a command 53 times ([MF](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)).

### Inferences (portability and cost for our bundle)
- **Thinking cap of about 512–1,024** (`configs/sampling.yaml` `thinking_budget`).
  - Declarative: yes.
  - Cost: none, and it saves time.
  - Evidence: four studies show no solve loss and fewer stuck or fatal turns.
  - The lowest-risk time-safety knob. Never turn thinking off.
- **Budget line in every skill-script output** (BUDGET: call k of N, elapsed). Implemented as a skill-script footer, with calls counted in a `.git/`-local state file.
  - Declarative: yes.
  - Cost: about 0 extra calls, a few tokens per result.
  - Use it for facts ("call 22 of 40, no edit yet; best candidate X L105–118"), not commands: edit pushes are followed 0–9% of the time.
  - Limitation: the stock `read_file`, `run_command` and `edit_file` do not carry it, so it undercounts unless all calls go through scripts.
- **Clock warnings like Zavdi's P2_A** need the harness to inject messages.
  - With stock tools we cannot inject them, except through a skill-script footer, which only appears when the model calls a script.
  - Partial: yes, if most actions go through scripts.
- **Hidden hard cap above the announced one** (prompt says 28–32, eval_config cap 40).
  - Declarative: yes.
  - Evidence: mixed (held-out +10, leaderboard −5).
  - Must be checked against the 12 h fit: 120 × 8 min = 16 h > 12 h, so the time cap or average time must keep about 6 min/task.
- **Prompt-only phase plans and "edit by call N"**: expect no effect on 31B. Cheap to keep as a soft guide, but do not count on it.
- **Do not add rules that cost calls** (GB). The call limit binds about 5× more often than the clock.

### Gaps
- No footer-on vs footer-off ablation exists (MF).
- No study measured an injected budget message with stock tools on the real scorer.
- Zavdi's warnings were tested only under a virtual clock, not on the leaderboard.

## Theme 2: context-window management (what to feed, pinning the issue, truncation, memo/scratchpad, context length vs accuracy)

### Takeaway
The scorer runs at 32,768 tokens and applies ADK compaction at 14,336 tokens. Compaction keeps only the last 5 events plus a text-only summary, so the issue and all tool results are dropped. The tricks that address this are:
- a short MEMO line restating the files, lines and state, re-emitted by scripts;
- truncated, de-noised tool outputs: a 3,500-char cap, the last 25 lines, `--tb=short`, library frames collapsed;
- avoiding context overflow, which grades as an empty patch.

Bounded reads, output caps and a STATE breadcrumb on their own were null in GB. Giving the model better localisation or test context did not raise solves. Giving it **experiment outcomes** (a strong model's tool calls and results) did, from 3.4% to 35%.

### Cited Findings
- Compaction:
  - "once a prompt exceeds 14,336 tokens, the model summarizes all events except the last five ... the verbatim issue and every tool result ... are dropped."
  - 38 of 40 tasks were compacted, first at a median of 114 s, at a cost of 19 s each.
  - Avoiding compaction with an AgentTool cut compactions from 65 to 0 but resolved 18 vs 20, and "overflowed the 32k context in five tasks".
  - — [GHG](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/new-writeup-1792515810319)
- MF MEMO:
  - A line of at most 250 chars built from sqlite state, for example `MEMO: edited pay/text.py L9 at call 2; not run since the edit; patch not checked`.
  - The prompt says: "A line starting with MEMO: means earlier results may be gone from your context: trust its files, lines and state."
  - A fitted estimator `prompt_tokens ~ 5200 + 0.2953*chars + 336*calls` switches show and search to compact output from 14k tokens.
  - "A context overflow ... is graded with an EMPTY patch (8 runs ... lost their edits)."
  - "footers were 20% of all tool output."
  - — [MF repo](https://github.com/lspecian/gemma4-moving-failures)
- MF output shaping:
  - Output is capped at 3,500 chars, because the harness cuts at 5,000.
  - run.py prints the exit status and the last 25 lines, uses `--tb=short`, drops pytest noise, collapses site-packages frames, and dedups "same output as call N".
  - Search returns at most 10 hits of 110 chars each, every hit with its enclosing function.
  - — [MF repo](https://github.com/lspecian/gemma4-moving-failures)
- JSON-escaped tool results broke edits: "up to 70% of an early version's edits failed because tool results reach the model JSON-escaped". — [MF](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)
- GB context nulls: a disk ledger, a STATE breadcrumb, a bounded `read_file` (≤80 lines), `run_command` tail −30, and an output cap of 4096 → 1024 were all null or refuted.
- GB costs: "The issue text entered the context once but was paid for on every turn: 37% of all prompt tokens in one task." File reads were 44% of context growth in early versions.
- GB setup advice: "Make the local window match the platform first, or the hardest tasks drop out unseen."
- Sources for the three GB items above: [GB](https://www.kaggle.com/w/125981)
- Removing 3 unused graph tools: compactions 1.19 vs 1.29 (p 0.38), solves 9 vs 11. — [WMA](https://www.kaggle.com/w/124353)
- Channel matters for injected facts:
  - At a decision turn, a concrete fact delivered through tool output was complied with 0/8 times, through the system prompt 1/8, and through a user message 4/8. All 4 user-message compliances were rejected on blind reading.
  - "Seeing is not using": 93% of losing traces displayed the gold lines.
  - — [CWR](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/capability-without-reliability)
- Smaller context claims:
  - TopoSWE claims folding context from 24.6k to 6.4k tokens raised 31B from 35.3% to 41.0% on SWE-bench Lite. Unverified. — [TopoSWE](https://github.com/Ritabanm/gemma-4-developer-agent-paper)
  - Long-thought turns (>1,500 tokens) appeared in 71/117 failing vs 37/129 passing rollouts. — [Zavdi](https://raw.githubusercontent.com/Aeterna-Data-AI-ML-Research/Kaggle-Gemma-4-Developer-Agent-Competition/main/PAPER.md)
- The `read_file` default shows "only the first 150 lines, so re-reading without a range shows nothing new". — [Baako rules](https://raw.githubusercontent.com/shawnbaako/gemma4-agent-failure-analysis/main/prompts/measured_rules.md)

### Inferences (portability and cost)
- **MEMO plus state file in skill scripts.**
  - Declarative: yes, with stdlib scripts keeping state in `/workspace/.git/`, not `/tmp` (MF saw a cross-task leak through a shared /tmp).
  - Cost: 0 calls.
  - It protects against losing the issue and the edited lines after compaction. The issue can be re-shown from the `problem_description` session variable if that is templated into the prompt, but the prompt itself is not compacted, only events.
- **Output trimming wrappers** (a test runner printing the exit code plus the last 25 lines, a capped search).
  - Declarative: yes, as a skill.
  - Cost: none.
  - Directly evidenced as a fix for loops and edit failures in MF, though null in GB in the stock-tools form.
- **Do not try to avoid compaction with an AgentTool or sub-agent isolation.** It ties and risks a 32k overflow, which grades as empty.
- Pinning facts through tool output is the weakest channel for *instructions*, but MF shows it works for *read suggestions*, at 70%.

### Gaps
- Whether the scorer's compaction threshold can be changed from the bundle is not established.
- No study measured accuracy against context length directly on the competition harness.

## Theme 3: solving hints (reproduction first, pytest exit codes, test selection, edit formats, self-check, submit loops)

### Takeaway
**Edit format is the one mechanical lever with large measured effects.**
- 44% of 31B `edit_file` calls were rejected because one string argument swallowed the next. Up to 70% of edits failed in MF's early version, and 36% in GB.
- A heredoc str.replace with an exactly-once check, or line-number edits, avoid most of this.

Verification gates, test-before-submit gates, pre-submit review and "read the tests" moved failures between wrong and empty but did not raise solves. Reproduction-first is supported indirectly: strong models ran 4.4 experiments before editing versus Gemma's 1.7, and handing Gemma those results lifted success tenfold. Asking Gemma to run them itself is mostly ignored.

### Cited Findings
- Edit format, MF and stock tools:
  - "44% of 31B's edit calls were rejected because one string argument swallowed the next". 179 of 411 `edit_file` calls lacked `old_string`, because the model opened the string with `<|"|>` and closed it with a backtick.
  - Parser hang rates in fuzzing: 21.5% for a skill call with a list argument, 0.2% for a single string.
  - — [WMA](https://www.kaggle.com/w/124353)
- Edit format, GB and the heredoc fallback:
  - `edit_file` failed on 36.1% of 6,905 calls, and the model resent it "like a stuck key". About 15 edit-tool prompt variants were null or refuted. — [GB](https://www.kaggle.com/w/125981)
  - "`edit_file` and `write_file` were dropped after about a third of their calls arrived malformed". Edits switched to a heredoc with an exactly-once check. — [Same Tasks](https://raw.githubusercontent.com/Muhammad-Dabeer-23/gemma4-agent-paper/main/docs/paper_writeup.md)
  - Baako's rule: no backticks, `\"` or `\n` in edit strings. After "mandatory input parameters are not present", re-anchor or use a `python3 - <<'EOF'` str.replace. — [Baako rules](https://raw.githubusercontent.com/shawnbaako/gemma4-agent-failure-analysis/main/prompts/measured_rules.md)
- On E2B, 39 of 41 "old matched 0 times" rejections were whitespace-only. — [draculess99](https://github.com/draculess99/Gemma4-Coding-Agent-Research)
- MF's argfix.py repairs "a JSON list packed into one string, the whole command in one string, a flag glued to its value, placeholders copied from a usage line". Footers never use JSON or arrays. — [MF repo](https://github.com/lspecian/gemma4-moving-failures)
- Reproduction and experiments:
  - Before its first edit, the strong model "ran 4.4 experiments per attempt against Gemma's 1.7, designed to expose the failure (one compared a reference implementation over generated inputs and printed every mismatch; Gemma tried one example)".
  - Handoff of those results lifted Gemma from 3.4% to 35%, and to 44% with reasoning.
  - A ready-made probe tool was used in 2 of 46 attempts.
  - — [MF](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)
- MF prompt text:
  - "Reproduce the issue's own example through the public entry point it uses, with native types … not by calling the helper you suspect."
  - "Before your first edit, read one existing test of the code you will change … and mirror how it checks this kind of behaviour: exception types, message wording, output format."
  - After `NOREPRO_NUDGE = 2` non-reproducing snippets: "sweep the invariant over many inputs in ONE snippet, or edit the most suspicious line now".
  - — [MF repo](https://github.com/lspecian/gemma4-moving-failures)
- Reproduction for title-only issues: "3 of 4 fixes guessed from such two-word titles fail the hidden tests". The rule caps the reproduction at 2–3 calls with `timeout 20`. — [Baako rules](https://raw.githubusercontent.com/shawnbaako/gemma4-agent-failure-analysis/main/prompts/measured_rules.md)
- Tests shown in context: delivering the repo's own tests of the code being read gave 46 vs 45 solves. — [MF](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)
- Gates:
  - Zavdi's pytest gate before submit: WT 48/150 vs 50 without it ([Zavdi](https://raw.githubusercontent.com/Aeterna-Data-AI-ML-Research/Kaggle-Gemma-4-Developer-Agent-Competition/main/PAPER.md)).
  - MF's verify gate: wrong 55 → 41, empty 15 → 29, passes 43 → 43 ([MF](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)).
  - GB: pre-submit review, existing tests before submit and a verify protocol were null, and capping the post-edit verify loop was refuted ([GB](https://www.kaggle.com/w/125981)).
- Selecting by tests: "existing tests pass" flags 19% of losers vs 7% of winners. The no-oracle selector "edits source, was submitted, tested after the last edit" recovers 40% of the oracle gain. — [CWR](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/capability-without-reliability)
- Hidden-test names: 49% of 134 wrong patches "missed a name, message or behaviour the hidden tests expect but the issue does not state". MF's prompt passage says the hidden tests use the statement's names character for character. — [MF](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)
- Fix size: no gold patch longer than 80 lines was ever solved, 0 of 27 runs. — [WMA](https://www.kaggle.com/w/124353)
- Self-check script: MF's check_patch flags test and runner-config edits and scratch files, compiles and imports changed modules, and "Ends with READY or a list of problems". — [MF repo](https://github.com/lspecian/gemma4-moving-failures)
- Submit mechanics: `submit_patch` ends the task for all agents; the working tree is graded even without submit. A fixer without submit looped until its budget ran out. — [Same Tasks](https://raw.githubusercontent.com/Muhammad-Dabeer-23/gemma4-agent-paper/main/docs/paper_writeup.md)
- Syntax gate claim: TopoSWE's syntax/scope gate (AST parse, unbound names, arity) took 41.0% to 44.7% with syntax errors 9.1% → 1.8%. Unverified, on SWE-bench Lite. — [TopoSWE](https://github.com/Ritabanm/gemma-4-developer-agent-paper)

### Inferences (portability and cost)
- **Edit via a skill script or heredoc**: exactly-once str.replace, whitespace-tolerant matching, or line-range edits, with literal-text guidance in the prompt.
  - Declarative: yes.
  - Cost: 0 extra calls, and it saves the wasted retries.
  - The highest-confidence mechanical fix. Also audit for list or array arguments in skill calls, given the parser hangs.
- **Harness-run experiment script.** Run the issue's example through the public entry point plus a sweep over generated inputs, then print mismatches and the exit code.
  - Declarative: yes, as a skill.
  - Cost: about 1–2 calls and 20–60 s.
  - Best-supported "raise the ceiling" idea, but it only works if the model sees the output, so make it a mandated early step rather than optional; optional tools were used 2/46 and 2/22.
- **Test runner wrapper** that prints the pytest exit code (0/1/2/5) and a short failure tail. Declarative: yes. Cheap. It supports the "tested after the last edit" selection signal.
- **check_patch-style self-check** (compile/import changed modules, flag test edits and scratch files). Declarative: yes. One call. Evidence: hygiene only, not solves.
- **Pre-submit gates, reviewers and mandatory verify loops**: expect a move from wrong to empty and no solve gain. Skip, or keep only as soft guidance.

### Gaps
- No head-to-head solve comparison of heredoc vs `edit_file` on 31B exists. The evidence is failure rates, not solves.
- Reproduction-first has never been isolated as a single A/B on 31B on the scorer.

## Which write-ups report measured effects of prompt changes on Gemma 4 31B or smaller, and what failure modes do they quantify?

### Takeaway
At least 9 write-ups measure prompt or config changes. None found a prompt change that beats noise on 31B. The only positive scaffold result is on E4B, from 10.0% to 15.4%.

Quantified failure modes, and what fixed them:
- **Malformed calls:** 44% of edits, 6.7% malformed overall. Fixed only by changing the tool or format, or by an adapter (6.7% → 1.9%), not by prompting.
- **Identical-call loops:** up to 34.6% of calls. Thinking off makes them worse; a "never repeat" prompt line made them worse.
- **Paralysis or over-exploration:** 37–45% of losses. Moved to wrong patches by edit pushes; not fixed.
- **Wrong file:** only 14–15%.
- **Wrong fix in the right place:** the majority, 52–71%. Nothing fixed it, except experiment outcomes in context (the handoff).

### Cited Findings
- Prompt and config change results by study:
  - WMA, "never repeat" line: 11 vs 14 ([WMA](https://www.kaggle.com/w/124353)).
  - Same Tasks, stricter prompts: 11 vs 12 ([Same Tasks](https://raw.githubusercontent.com/Muhammad-Dabeer-23/gemma4-agent-paper/main/docs/paper_writeup.md)).
  - Haresh, edit-plan checkpoint: 32 vs 29 (n.s.) ([Where the Fix Lives](https://github.com/Haresh276/where-the-fix-lives)).
  - GHG, v30 ("name every file to change, check git diff --stat") and v32 ("think briefly"): p = 1.0 and p = 0.77 ([GHG](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/new-writeup-1792515810319)).
  - Thakur, empty system prompt: within 3 of 129 tasks ([GHG](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/new-writeup-1792515810319)).
  - GB: "Most wording changes stayed inside the noise" ([GB](https://www.kaggle.com/w/125981)).
  - Nguyen, E4B five-arm test: no change detected ([arXiv](https://arxiv.org/abs/2611.16485)).
  - Toeda, E4B scaffold: +5.4 pp ([Zenodo](https://zenodo.org/records/23834104)).
- Form rules work, judgement rules do not: "rules about form are followed, but rules about judgement or pacing are not". — [CWR](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/capability-without-reliability)
- Mandatory first steps work, mandatory stops do not:
  - An optional skill told to run first was still skipped: grep came first in 8/10 tasks. As a fixed first step it was adopted in 37/40.
  - A locator told to stop went on to fix in 16–35 of 40.
  - "Instructions that add a step are followed; instructions that withhold the goal are not."
  - — [WTE](https://www.kaggle.com/w/119938); [GHG](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/new-writeup-1792515810319)
- Malformed calls: rft2 cut malformed calls from 6.7% to 1.9% with no leaderboard change ([MF](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)). E4B with a forced skill had 93 vs 72 failed edits and solved 7 vs 10 ([WMA](https://www.kaggle.com/w/124353)).
- Failure shares:
  - Paralysis was 54/121 of first divergences ([CWR](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/capability-without-reliability)).
  - Wrong location was 14%, wrong logic 19%, and missed unstated names 49% ([MF](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)).
  - 52% right file wrong fix, 15% wrong files only, 12% nothing edited ([Same Tasks](https://raw.githubusercontent.com/Muhammad-Dabeer-23/gemma4-agent-paper/main/docs/paper_writeup.md)).
  - 9/33 timed out before any edit and 1 edited a wrong file ([WTE](https://www.kaggle.com/w/119938)).
  - 46/52 empty-diff timeouts never attempted an edit, though 47/52 had read the gold file ([Zavdi](https://raw.githubusercontent.com/Aeterna-Data-AI-ML-Research/Kaggle-Gemma-4-Developer-Agent-Competition/main/PAPER.md)).

### Inferences
- **Spend prompt effort on form**: call syntax, literal edit text, the order of fixed first steps. Skip judgement rules. Put pacing information into tool outputs or config caps.
- **Size every A/B for noise.** One public-LB reading has an SD of about 1.5–1.9 tasks, and a same-bundle rerun moved 1.17 pp, so prompt A/Bs on fewer than about 50 tasks are mostly uninformative.

### Gaps
- Prompt texts are withheld by most authors (Nguyen, GB, WMA) until after Dec 2, so wording-level comparisons are not possible.

## What did the "moving failures around" author (lspecian) find about what information in context matters?

### Takeaway
**"Gemma uses information the harness hands it but rarely acts on instructions to gather it."**

What mattered was *experiment outcomes* in context: tool calls and results that expose the failure. They lifted Gemma from 3.4% to 35%, and to 44% with the strong model's reasoning. Localisation, read suggestions and the repo's own tests did not change solves. Most wrong patches miss unstated names or behaviour that the hidden tests expect.

### Cited Findings
- Abstract: "it follows read suggestions 70% of the time and edit suggestions 0–9%; a ready-made experiment tool was used in 2 of 46 attempts; the right tests, shown without being asked for, did not change outcomes." — [MF](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)
- The handoff on 23 tasks that some DeepSeek run solved and no Gemma run did: own exploration 3.4%, strong-model tool calls and results 35%, plus reasoning 44%. "The exploration rarely read files Gemma had not also read". The difference was experiments: 4.4 vs 1.7 per attempt. — [MF](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)
- Of 134 wrong patches, 49% missed an unstated name, message or behaviour, 19% had wrong logic, and 14% the wrong location. — [MF](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)
- Design principle: "the model is good at local decisions … and bad at global ones (when to stop reading, when to submit, remembering what it saw). The scripts carry the global part." — [MF repo](https://github.com/lspecian/gemma4-moving-failures)
- The names line: under shown code, at most 3 names used there but defined elsewhere that relate to the task, never repeated. Rationale: the model's thinking asks "where is X set?" before a read. — [MF repo](https://github.com/lspecian/gemma4-moving-failures)
- Their scripted v24 did not clearly beat the public stock-tools Budget-Fit bundle: 46 vs 40 of 113 (p = 0.24), and 34:34 on unseen repos. It produced fewer empty patches and more wrong ones. — [MF repo](https://github.com/lspecian/gemma4-moving-failures)

### Inferences
- The portable form is a **mandated early skill call** that runs the issue's example plus an input sweep or differential check and prints the mismatches.
  - It turns "experiments" into context instead of asking the model to design them.
  - Cost: about 1–2 calls and under 60 s.
  - Being mandated as a first step follows the "add a step is followed" rule (37/40 adoption).
- Generating the sweep automatically without knowing the expected behaviour is the hard part, and is unsolved in the write-ups.

### Gaps
- The handoff used a strong model's experiments. Nobody showed that a *scripted, model-free* experiment generator reproduces the gain. That remains the key untested hypothesis.
