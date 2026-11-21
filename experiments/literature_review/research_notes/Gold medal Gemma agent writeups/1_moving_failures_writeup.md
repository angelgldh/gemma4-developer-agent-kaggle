# Write-up 1: "Moving Failures Around" (Luis Specian, Kaggle paper track, Nov 9 2026)

Sources:
- W = the pasted Kaggle write-up, `data/write_ups/raw/writeup1.md` (primary source; Kaggle URL per its citation: https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around). Section and line references are to that file.
- R = repo README, https://github.com/lspecian/gemma4-moving-failures (fetched 2026-11-20, partial and paraphrased by the fetch tool; used only to clarify W).

Note on the paste: W says "(Figure 1)" (F3) and "(Figure 2)" (F4), but the figures were not captured. Their tables are in the text. No prompt text is quoted anywhere in W. "Run ids in brackets ([E075]) index the per-task outcome tables in the repository" (W §4).

## Q1. Core thesis: "shown" vs "instructions to find it", and how failures moved

### Takeaway
Changes to when the agent edits, adding review, more time, fine-tuning and test delivery all left solves the same (within about ±1). They only moved tasks between "wrong patch" and "empty patch". Gemma acts on information placed in its context: it follows a "read the top candidate" suggestion 70% of the time. It rarely acts on instructions to go and get information: edit suggestions are followed 0–9% of the time, and a probe tool was used in 2 of 46 attempts. What it lacks is the results of experiments designed to expose the failure. Given a strong model's tool calls and their results, its success rate on hard tasks rose from 3.4% to 35%.

### Cited Findings
- Thesis, as stated in the abstract: "Gemma uses information the harness hands it but rarely acts on instructions to gather it: it follows read suggestions 70% of the time and edit suggestions 0–9%; a ready-made experiment tool was used in 2 of 46 attempts; the right tests, shown without being asked for, did not change outcomes." — [W, Abstract](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)
- "Changing when the harness pushes the model to edit, adding a review, or giving it more time moved up to 14 of 113 tasks between 'wrong patch' and 'no patch'; solves stayed within ±1." — [W, Abstract](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)
- "Much of what Gemma lacks is information from experiments." — [W, Abstract](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)
- F1: "Interventions on when to act shift tasks between 'no patch' and 'wrong patch', which score the same. The tasks that move are those the model cannot fix correctly either way." — [W §F1](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)
- F5: "Gemma acts on what the harness puts in front of it, not on instructions to act." — [W §F5](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)
- F5: "The harness can deliver facts; the experiments that produce the decisive facts need a judgement Gemma does not make." — [W §F5](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)
- Conclusion: "within one 8-minute attempt, a small model's main limit here is not writing fixes but finding the facts that make a fix right, and it seldom seeks them when told to. Delivering static facts (the right tests) did not help; what helped was the outcome of experiments designed to expose the failure. Raising the ceiling needs those outcomes produced without the model's judgement, or more attempts with selection." — [W §7](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)
- Outcome taxonomy used for every run: pass / wrong patch / empty patch. Timeouts are counted separately in F3. — [W §4, §F3](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)
- Taxonomy of wrong patches (F6): of 134 wrong patches, "each read and classified with model assistance":
  - 49% "miss a name, message or behaviour the hidden tests expect but the issue does not state" (unstated requirements)
  - wrong logic 19%
  - wrong location 14%
  - incomplete 11%
  - tooling 1.5%

  — [W §F6](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)
- The author links the unstated-requirement share to SWE-Bench Pro, which reports "a 3× drop when interface specifications are withheld, consistent with our unstated-requirement share". — [W §6](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)
- Pitfall (a) reversed the diagnosis. At a community estimate of 12 tok/s, "our agents solved 25/113 with ~60% empty patches, and 'never edits' looked like the main failure". At the measured 35 tok/s, the same agents "solved ~42%, empty patches fell to 17–29%, and the failure that remained was fix quality." — [W §4](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)

### Inferences
- "Shown" means content the harness places in the model's context without the model asking: the footer under each tool result, tests printed with code being read, and replayed strong-model tool results. "Instructions to find it" means suggestions or tools the model must choose to call or act on: edit pushes, co-change hints, the probe tool. The write-up's evidence is that Gemma reliably takes the next read the harness hands it, but does not decide on its own to run experiments.
- Failures moved in both directions:
  - A verify gate moved wrong patches to empty (55→41 wrong, 15→29 empty).
  - "Edit now" moved empty patches to wrong (29→21 empty, 41→50 wrong).
  - Parallel scouts moved wrong patches to empty (19→7 wrong, 4→18 empty) and also cost solves (15→13).
- Our main failure modes (incomplete fixes, misread specs) roughly match their "unstated requirements" (49%) and "incomplete" (11%) categories.

### Gaps
- No per-category counts of wrong patches before and after each intervention. The taxonomy is given once, over 134 wrong patches; which runs they came from is not stated.
- How "classified with model assistance" worked (which model, what codebook) is not described.

## Q2. Exactly what information was injected or removed (what, format, size, step, how generated)

### Takeaway
Information was injected in four ways:
- A deterministic footer under every tool result. It names the next call with its arguments filled in, gives a budget line, refuses repeated calls, and adds a `MEMO:` line that restates the task after compaction.
- The repository's own tests of the code being read (v27), printed at no call cost.
- Co-change hints from git history.
- In the handoff study, a strong model's recorded exploration (tool calls and results, with or without its reasoning) up to its first edit.

Two things were removed: JSON-escaped stock tool output, which the scripts replaced, and in one condition the strong model's reasoning and text.

### Cited Findings
- Footer content: the task memory "drives a footer under every result: the next call with its arguments filled in, a budget line, refusals of repeats, and a MEMO: line that restates the task after compaction." — [W §3](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)
- The footer comes from `flow.py`, "the flow engine that writes a footer under every result". — [R](https://github.com/lspecian/gemma4-moving-failures)
- Two SQLite stores back it:
  - "a code index (symbols, references, imports, which tests exercise what, co-change from git history, full-text search)"
  - "a task memory (calls, reads, candidates, edits, checks)"

  — [W §3](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)
- Why the memo is needed. Context is 32,768 tokens; "at 14,336 tokens ADK replaces all but the last 5 events with a model-written summary of their text (tool calls and results are dropped)." — [W §2](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)
- Removed: stock file tools. "With the stock file tools, up to 70% of an early version's edits failed because tool results reach the model JSON-escaped (with thinking off, one repeated a command 53 times)." — [W §3](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)
- show.py returns "a function plus where its names are defined" (definitions are attached automatically). — [W §3](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)
- Delivered tests (v27): "prints the repository's own tests of the code being read, at no call cost; it showed a file the hidden tests modify in 64% of findable tasks, yet scored 46 vs 45 and 35 vs 34, and the same on the tasks where the shown file was right (23 vs 23, 24 vs 22) [E086/E087]." — [W §F5](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)
- Co-change hint: "named a missed file in 5 of 6 runs; the model edited it once [E078/E079]." — [W §F5](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)
- Handoff injection: "replays a strong model's responses up to its first edit and then forwards every request to Gemma: Gemma continues with the strong model's exploration in its context and writes the fix itself. Optionally the replayed responses are stripped of reasoning and text, leaving only the tool calls and their results." — [W §4](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)
- What the strong model's exploration contained: "The exploration rarely read files Gemma had not also read: before its first edit the strong model ran 4.4 experiments per attempt against Gemma's 1.7, designed to expose the failure (one compared a reference implementation over generated inputs and printed every mismatch; Gemma tried one example), and sometimes read history or tests. It took a median of 23–34 calls before the first edit; Gemma's whole budget is 28." — [W §F4](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)
- Scouts. Two parallel sub-agents that "hand the solver locations and code cost it budget": 15→13 pass, 19→7 wrong, 4→18 empty [E110→E111]. With a time-only budget they tied (9 vs 8 of 23 tasks) and took 10% longer per task [E112/E113]. — [W §F1](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)
- Grounded review plus "read a test first" (8 min): 46→47 pass, 52→42 wrong, 15→24 empty [E069/E070→E073]. — [W §F1](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)

### Inferences
- In this study, static facts (relevant tests, co-change files, scout locations) did not raise solves. Dynamic facts did: the outputs of experiments that compare behaviour over many inputs. To get those outcomes "without the model's judgement", the harness itself would have to run the experiments and print their results. The author names this as the way to raise the ceiling but did not build it.
- Read in this light, our planned Agentless-style reproduction-test stage is a way to produce experiment outcomes with the harness rather than the model. The F5 probe result warns that a tool the model has to choose to call, or that needs the model to state expected behaviour, will mostly go unused.

### Gaps
- Footer formatting, exact wording and token size are not given in W (R points to `flow.py` and `docs/`, which another researcher covers).
- The sizes of delivered tests (lines or tokens) and how "findable tasks" was defined are not given.
- How the handoff transcript fits inside 32k context and 14,336-token compaction is not discussed.

## Q3. Agent structure, tools, prompts, budgets, sampling and thinking, model sizes

### Takeaway
A single declarative ADK agent (R: "agent-v24") with one skill of stdlib scripts:
- `locate.py`, BM25-style ranking of files and functions
- `show.py`
- `search.py`
- `edit.py`, line-range edits with syntax and import checks
- `run.py`
- `check_patch.py`
- `flow.py`, the footer engine

Budget: 8 min, 28 tool calls, 240 s command timeout, 4,096-token thinking budget. Only Gemma 4 31B was used as the agent model. No prompt text and no temperature are given.

### Cited Findings
- "Budget per task (ours): 8 minutes, 28 tool calls, a 240 s command timeout, a 4,096-token thinking budget." — [W §2](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)
- Model and serving: "Gemma 4 31B-it, QAT w4a16, vLLM with tensor parallelism over 4× L4: 33–39 tok/s decode." Limitations: "one agent model." — [W §2, §7](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)
- Tools: "locate.py (BM25-style ranking of files and functions), show.py (a function plus where its names are defined), search.py, edit.py (line-range edits with a syntax and import check), run.py (a bounded snippet or test) and check_patch.py." — [W §3](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)
- Scripts live at `agent/skills/repo-tools/scripts`, plus `flow.py`. — [R](https://github.com/lspecian/gemma4-moving-failures)
- "Over 30 agent versions, 4 trained LoRA adapters and about $215 of rented compute and API calls". Runs: "about 2,800 real-speed episodes (about 6,000 in all)". — [W §1, Abstract](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)
- Thinking matters for format. With thinking off, one agent repeated a command 53 times. — [W §3](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)
- Leaderboard variants used a quarter of the thinking budget and 36 calls. R adds that v30+ entries use a community "Budget-Fit" stock-tools agent, with thinking reduced from 4,096 to 1,024 or 512 tokens and calls raised from 28 to 36 or 44, "with the prompt's budget lines updated to match". — [W §F6](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around); [R](https://github.com/lspecian/gemma4-moving-failures)
- Strong models used as comparators (not as submissions): DeepSeek V4 Pro ("its model card reports 80.6% on SWE-bench Verified in maximum-effort mode") and V4.1 Flash. — [W §F3](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)
- Harness: swegemma 0.2.11; Docker sandboxes on linux/amd64. — [R](https://github.com/lspecian/gemma4-moving-failures)

### Inferences
- The "flow engine" moves behavioural policy out of the prompt and into tool output. The author cites Barbaste et al. (arXiv 2609.00006) on "behavioural policy moving from prompts into tools".

### Gaps
- No prompt passages, temperature or top-p, or sub-agent configs appear in W. The README fetch also showed none, and it noted "No temperatures are given". Smaller Gemma sizes (12B, E4B) were not reported.

## Q4. All results: leaderboard, local numbers, per-change deltas, noise, time per task

### Takeaway
- Local: about 42–47 of 113 (v22 46/113; v24 45/113).
- Unseen repositories: 34/99.
- Leaderboard: 0.12–0.24 for essentially the same bundle. The 0.24 came from resubmitting a 0.15 bundle unchanged.
- Noise is large: the same agent scored 46/113 twice with 6 tasks flipping each way. The author uses paired sign tests on discordant tasks.

### Cited Findings
- Setting: the public leaderboard shows 58 tasks. Local data is 129 tasks (fastapi, rich, requests, httpx); "with per-task environments 115 pass with the gold patch, and we use 113 (eval113)". In the shared stock environment, 52 of 129 gold patches pass. — [W §2, §4](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)
- Noise: "the same agent scored 46/113 twice with 6 tasks flipping each way." "Identical leaderboard submissions scored 0.12–0.24 (7–14 of 58)." — [W §1, §4](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)
- Statistics: "Arms are compared on the same tasks with a sign test on the tasks only one arm solves." — [W §4](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)
- F1 table (Pass / Wrong / Empty, before → after):

| Change (budget) | Runs | Pass | Wrong | Empty |
|---|---|---|---|---|
| time-only budget + verify gate (4 min) | E064→E065 | 43→43 | 55→41 | 15→29 |
| early "edit now" trigger | E065→E066 | 43→42 | 41→50 | 29→21 |
| grounded review + read a test first (8 min) | E069/E070→E073 | 46→47 | 52→42 | 15→24 |
| ~2 more minutes of model time (unseen repos) | E076→E081 | 34→34 | 44→49 | 21→16 |
| stock-tools agent, 38 tasks: rules for reliable edits | E106→E107 | 13→12 | 15→20 | 10→6 |
| two sub-agents that search in parallel first | E110→E111 | 15→13 | 19→7 | 4→18 |

  — [W §F1](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)
- F3 table:

| Model, tools, budget | Pass | Wrong | Empty | Timeouts |
|---|---|---|---|---|
| Gemma 4 31B, ours, 8 min at 35 tok/s (E075) | 45 | 50 | 18 | 12 |
| V4 Pro, ours, same (E082) | 49 | 31 | 33 | 27 |
| V4.1 Flash, ours, same (E083) | 50 | 14 | 49 | 58 |
| V4.1 Flash, ours, 30 min / 100 calls, unpaced (E084) | 67 | 44 | 2 | 0 |
| V4.1 Flash, stock tools, 30 min / 100 calls (E085) | 75 | 37 | 1 | 0 |

  Also: Pro vs Gemma 10:6, p = 0.45. Flash 50→67 with room (2 vs 19 discordant, p < 0.001). "Our scripts guard Gemma against its own failure modes (v22 46 vs 40 for a public stock-tools agent, 12:6, p = 0.24; tied 34:34 on unseen repositories) but do not help a strong model search (75 vs 67, p = 0.06)." — [W §F3](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)
- F4 handoff table, on the 23 tasks some DeepSeek run solves and none of four Gemma runs (E069, E070, E073, E075) solves:

| What Gemma has | Attempts | Solved | Tasks solved |
|---|---|---|---|
| its own exploration, 8 min (all 14 real-budget runs) | 296 | 3.4% | 10 solves in 14 runs |
| its own exploration, 30 min / 100 calls (E092) | 23 | 17% | 4 |
| strong model's tool calls and results, then its own fix (E090/E091) | 34 | 35% | 8 |
| same plus the strong model's reasoning (E088/E089) | 34 | 44% | 10 |

  "Gemma's attempts on these tasks succeed ten times as often"; "15 of the 23 tasks stay unsolved: information is the larger, not the only, gap." — [W §F4](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)
- F6, fix size and recency:
  - On unseen tasks, no gold patch longer than 80 lines was solved in any run (0/9). Gold patches of 10 lines or fewer: 19/38 solved in E081.
  - Over 1,440 real-speed attempts on eval113, tasks from 2024 or earlier passed 47% [41–52], against 32% [28–36] for 2026.
  - Within rich: 45% vs 24%. Within fastapi: 2025 H2 41% vs 2026 26%.

  — [W §F6](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)
- Transfer: unseen100 is "99 tasks from 99 repositories we never tuned on, created after the model's cutoff". v24 solved 34/99 in two runs (45/113 locally), and a public stock-tools agent tied (34, discordant 9:9). — [W §F6](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)
- Leaderboard:
  - Four submissions of their agent plus a stock-tools variant (v30): 7–8 of 58 (0.12–0.13).
  - "our variant with a quarter of the thinking budget and 36 calls 0.15 and, resubmitted unchanged, 0.24".
  - Public agent 0.18; with the same change, 0.15.

  — [W §F6](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)
- Best-of-n reading of the leaderboard:
  - Across 2,997 teams, median best score is 0.08 for the 639 teams with one submission, 0.13 with 4–6, 0.15 with 7–10 and 0.17 with 11–20. Teams at 0.22–0.24 have a median of 9–11 submissions.
  - "For an agent with a true rate of 0.13, the best of 8 submissions averages 11.3 tasks (about 0.19) and reaches 14 (0.24) one time in ten."
  - "the public top is consistent with selection, not evidence of a better agent; the private leaderboard scores two chosen submissions on other tasks."

  — [W §F6](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)
- Time per task and the 12 h limit: the budget is 8 min per task. About 120 hidden tasks are run "one after another within 12 hours" (120 × 8 min = 16 h nominal, but W does not discuss how this fits). "In this regime the time budget shapes every design choice". Normal tool time is about 13–25 s per task in their scripts. — [W §1, §2, §4](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)

### Inferences
- The leaderboard rate (about 0.13 on 58 tasks) is far below the local rate (about 0.40 on eval113). W does not explain the gap directly. F6 suggests two factors: recency (2026 tasks pass less often) and unseen repositories (34%).
- 8 min × ~120 tasks exceeds 12 h. Either many tasks finish early, or the harness enforces the limit some other way. This is unclear from W.

### Gaps
- No time-per-task distribution, and no total wall time for a full 120-task run.
- Figures 1 and 2 were not captured in the paste.

## Q5. What did not work, caveats, and the author's recommendations

### Takeaway
These did not raise solves:
- Timing pushes (verify gate, "edit now")
- Grounded review
- More time (about 2 min)
- Edit rules
- Parallel scouts
- Delivered tests
- Co-change hints
- The probe tool
- Three LoRA approaches (scripted oracle, RFT on own passes, DeepSeek distillation)

The recommendations focus on faithful pacing, failure-mode reporting, checking that the model actually uses a tool before building it, and measuring a strong model in your own harness.

### Cited Findings
- LoRA does apply on the scorer's stack. In a free Kaggle notebook, "a zero adapter left 5 greedy replies unchanged, a mild one and our trained adapter changed 3, and a loud one produced garbage." — [W §F2](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)
- Scripted-oracle LoRA (1,199 sequences of scripted oracle trajectories and relabelled states): raised P(edit | gold code visible) from 0.11 to 0.49, "but in real runs it solved 14 vs 16 with twice as many failed edits [E062/E063]." — [W §F2](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)
- rft2 (trained on the agent's own passing runs): "fixed call format (malformed calls 6.7% → 1.9%) and left the leaderboard score unchanged." — [W §F2](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)
- ds1 (41 successful DeepSeek trajectories, reasoning used as Gemma's thinking, turns that recall the upstream fix masked). On 24 unseen tasks it edited in 7 runs (23 without the adapter), ran 32.7 shell commands per run against 9.0, and solved 2 against 6 [E095/E096]. "One adapter learned to edit early, the other to explore long; neither learned the judgement or the speed behind them." — [W §F2](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)
- Probe tool. [E093]: "used in 0 of 10 tasks where it appeared when it required the model to state the expected behaviour (1/23 solved)". [E094], the no-input version for one-argument functions: "offered in 2 tasks; the probe was run in 2 tasks, once with inputs the tool misread, and 1/23 solved". — [W §F5](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)
- Pitfalls:
  - (a) Wrong speed estimate (12 vs 35 tok/s) reversed the diagnosis.
  - (b) They wrongly inferred that the chat template defeats the prefix cache; server counters showed 90% of prompt tokens cached.
  - (c) A loaded host made scripts take ~130 s per task instead of ~13–25 s. "We now gate every run on per-call tool time."

  — [W §4](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)
- Limitations:
  - "one agent model; four public repositories for tuning, 99 others for transfer"
  - 23 handoff tasks selected because Gemma failed them, "with one or two attempts per task and condition"
  - "the strong-model runs used a harness tuned on Gemma"
  - ds1 cut to 24 tasks by a server hang
  - 58 leaderboard tasks

  — [W §7](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)
- Guidance (verbatim): "pace evaluations at the measured speed and gate runs on tool time; report failure modes; expect timing, review and imitation changes to move failures rather than remove them; before building a tool, check whether the model will act on it without being told; measure a strong model in your own harness." — [W §7](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)
- Related-work positioning: "Agentless and Co-PatcheR rely on sampling budgets we do not have." Huang et al. (ICLR 2024): "unguided self-correction is unreliable." — [W §6](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)

### Inferences
- The author's remark that Agentless "relies on sampling budgets we do not have" applies directly to our planned staged pipeline with multiple SEARCH/REPLACE candidates. At 35 tok/s and 8 min, generating several repair candidates competes with exploration for the same budget. Our stage-scoring notebook should measure that trade-off.

### Gaps
- No negative results with smaller Gemma models, and no experiments with temperature or sampling.

## Q6. Ideas portable to our declarative bundle, ranked by expected gain / effort

### Takeaway
Ranked from best gain/effort to lowest:
1. Harness-run experiments. Run a reproduction and edge-case comparison automatically and print the mismatches, rather than offering a tool the model must choose to use. This matches the one lever that helped (handoff: 3.4%→35%).
2. A deterministic footer or next-call line plus a `MEMO:` that survives compaction.
3. Faithful local pacing and run gating, so our diagnoses are not reversed.
4. Failure-mode tracking that expects moves between categories, with paired sign tests.
5. Skipping LoRA imitation, scouts and timing pushes.

These rankings are my inferences from W's evidence, not claims made by the author.

### Cited Findings (evidence each idea rests on)
- Experiment outcomes are the decisive information: handoff with tool calls and results raised success from 3.4% to 35% (44% with reasoning). The strong model ran 4.4 experiments before its first edit, against Gemma's 1.7. — [W §F4](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)
- Experiments must be produced "without the model's judgement": a probe that requires the model to state expected behaviour was used 0/10 times. — [W §F5, §7](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)
- A suggested "next read" is followed 70% of the time, so pre-filled next calls in the footer work for reads. — [W §F5](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)
- ADK compaction at 14,336 tokens drops tool calls and results, which motivates the MEMO line. — [W §2, §3](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)
- Custom scripts beat stock tools for Gemma (46 vs 40, p = 0.24, not significant) but tie on unseen repos (34:34). JSON-escaped stock tool output broke up to 70% of edits in an early version. — [W §3, §F3](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)
- Unstated requirements are 49% of wrong patches. — [W §F6](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)
- Leaderboard variance is 7–14 of 58 for the same bundle. — [W §4, §F6](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/moving-failures-around)

### Inferences (ranked)
1. **Harness-run, judgement-free experiments, with results shown in context** (high gain, medium effort).
   - What: a skill script that, after localization, automatically runs the reproduction test, the candidate's existing tests, and a differential check (for example old vs new behaviour over generated inputs) and prints the mismatches. Run it as a fixed step: a SequentialAgent stage, or a step mandated by the skill, whose output enters context. Do not leave it as an optional tool.
   - Requires: helper Python in `skills/`, plus a stage in agent.yaml so the model does not decide whether to run it.
   - Risk: the author did not build this version (only the opt-in probe, which went unused), so the gain is unproven.
2. **Deterministic footer / flow engine in every script's output** (medium gain, low-medium effort).
   - What: each helper script prints the next suggested call with its arguments filled in, a budget line, a refusal of repeated calls, and a `MEMO:` that restates the task. This is our fix for over-exploration and loss of the task after compaction. W gives no isolated ablation of the footer itself.
   - Requires: a small SQLite or JSON task memory in `/tmp` that our scripts share.
   - Caveat: footers that push edits were ignored (0–9%), so use the footer for reads and facts, not commands.
3. **Show definitions with code** (low effort). show.py returns a function plus where its names are defined. This fits our numbered-code localization stage.
4. **Pace local evaluation and gate runs on tool time** (high value for decision quality, medium effort). Pacing matters especially because our E4B local runs and Kaggle 31B timings differ. Pitfall (a) shows a wrong speed assumption can invert the diagnosis.
5. **Report pass/wrong/empty transitions and use sign tests on discordant tasks** (low effort). On 24 dev tasks, expect ±1–2 to be noise (6 flips each way on 113).
6. **Expect "verify gate", "edit now", review and more-time changes to move failures, not fix them.** De-prioritize them and parallel scouts (which cost 2 solves). De-prioritize LoRA imitation (all three adapters failed to raise solves). rft2's lift in call format (6.7%→1.9% malformed calls) is the only adapter win.
7. **Submission strategy:** with leaderboard variance of 7–14/58, do not pick final submissions from public leaderboard scores alone. Choose on a local paired comparison.

### Gaps
- No evidence in W on whether harness-forced experiments (as opposed to opt-in ones) help. This is the key open question for idea 1.
- No footer-on vs footer-off ablation is reported.
