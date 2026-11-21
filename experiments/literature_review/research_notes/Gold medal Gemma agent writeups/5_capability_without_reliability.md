# Capability Without Reliability: Replaying Failure Decisions of Gemma 4 31B (Alberth Moreira, Paper Track, Nov 10 2026)

Primary source: the user's paste of the Kaggle write-up (`data/write_ups/raw/writeup5.md`), canonical URL [Writeup](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/capability-without-reliability). All findings below come from that page unless another source is named. Licence: CC BY 4.0. Figure 1 (an outcome grid for the 480 continuations) is only a caption in the paste. Its content is partly given in the text (see Q2). The companion notebook and the "Replay tables" dataset are named under Project Links, but the paste has no URLs for them, so I did not fetch them. I did not open the forum threads [6] and [7] either; the numbers taken from them are as the write-up reports them.

## Q1. Exact method: agent, tasks, how the failing turn was chosen, replay setup, sampling settings, sample counts

### Takeaway
They replayed the model on rebuilt contexts that matched the logged prompts token for token (0-token difference). The points were 13 "content decision" failure turns (wrong place, wrong fix, verification) in 10 tasks, taken from a vanilla-harness 31B agent ("v3"). Each point got 16 one-turn continuations at T=0.2 and 16 at T=1.0, both with top-p 0.95. A rule written per task before sampling judged the outputs, and one author then read the positives blind.

### Cited Findings
**Platform and agent**
- Harness: 4xL4, vLLM 0.19.1, swegemma 0.2.11, ADK 1.36.1, 12-hour budget ("roughly five minutes and a few dozen tool calls per task"), 32,768-token context with automatic compaction. — [Writeup](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/capability-without-reliability)
- Agent "v3": the official harness with a short system prompt, a budget of 28 tool calls, an 8-minute clock, temperature 0.2, top-p 0.95, a 4,096-token thinking budget, on gemma-4-31b-it-qat-w4a16-ct. — [Writeup](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/capability-without-reliability)

**Run-to-run spread (the motivation)**
- Five submissions of the same package scored 0.19, 0.17, 0.16, 0.18 and 0.24 on the public set, i.e. 11, 10, 9, about 10 and 14 of 58 tasks (mean about 11, SD about 1.9 tasks). The author does not control seeds or scheduling on the platform, so sampling is treated as "the most likely, but not the only" source of the spread. — [Writeup](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/capability-without-reliability)
- Local benchmark "G37" (37 tasks from repositories never used for training), five runs per task: 6 tasks always solved, 6 sometimes, 25 never. A task that failed five times succeeds 4.2% of the time on the next run. — [Writeup](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/capability-without-reliability)

**Data pool**
- 854 valid sessions of the same agent family on 222 distinct tasks: 40 of the 129 competition tasks plus 182 imported from open-licence repositories, each with its own test environment. Excluded: 27 sessions lost to infrastructure and 30 duplicates. — [Writeup](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/capability-without-reliability)
- Their test environment installs inline_snapshot, dirty_equals and pytest-httpbin. The provided sandbox lacks them, and without them "27 fastapi tasks cannot pass even with the official fix" (forum ref [7], discussion/753370). — [Writeup](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/capability-without-reliability)
- The judge is deterministic: identical patches always got identical verdicts. — [Writeup](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/capability-without-reliability)
- A "sometimes" task is one with at least one winning and one losing session of the same agent. — [Writeup](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/capability-without-reliability)

**How failure turns were identified**
- First divergence: each of the 121 losing sessions in the 36 "sometimes" tasks was compared turn by turn with winning sessions of the same task, and the first point where the paths separate was labelled. Local benchmark sessions were read by hand. For the older bench the labels came task by task from patches, judge logs and session skeletons. — [Writeup](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/capability-without-reliability)
- Replay selection: every content decision (wrong place, wrong fix, verification) of the v3 agent whose context could be rebuilt exactly, meaning before the first compaction or from a logged request. That gave 19 candidates. Manual reading before any sampling dropped 4 of them: one loser had in fact decided correctly at that turn, one turn was a debug print, and two had a partial compaction before the point. That left 15. Two verification points from a task with no winning session were kept only as measurements, so the rule-judged set is **13 points in 10 tasks**. Paralysis points were not replayed; the selection covers content decisions only. — [Writeup](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/capability-without-reliability)

**Replay setup**
- Each context was rendered with the competition chat template, the v3 system prompt and the tool schemas of the logged request. Each was checked to produce exactly the logged prompt token count: difference 0 for all 15 points offline and for every one of the 480 served requests. "No instruction or hint was added." — [Writeup](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/capability-without-reliability)
- Sampling: 16 continuations per point at T=0.2 (the competition setting) and 16 at T=1.0, top-p 0.95, one turn each. That is 15 x 32 = 480 continuations, of which 13 x 16 = 208 per temperature are in the rule set. Another 10 identical-seed pairs tested reproducibility. They did not reproduce exactly, so only rates are compared. — [Writeup](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/capability-without-reliability)
- Judge: before sampling, the author wrote one rule per point that encodes what separates winners from losers. Examples: "decoding a byte stream per line instead of decoding a chunk with errors='replace'" and "raising the sign to the derivative order instead of negating the whole filter". Each rule was calibrated so that every recorded winning call passes, the losing call fails and the official fix passes. Among recorded sessions where the rule fires, the task is resolved 80% to 100% of the time, depending on the task. — [Writeup](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/capability-without-reliability)
- Blind check: one author, blind to arm, temperature and verdict, read all 3 judge-positive samples plus 30 random controls. 2 of the 3 positives were rejected because the tool call was malformed and the harness would have refused it. None of the 30 controls was correct. A pre-registration and SHA-256 manifests written before sampling are in the dataset. — [Writeup](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/capability-without-reliability)

### Inferences
- The method is the main reusable contribution. It needs exact prompt reconstruction (checked by token count), judges written before sampling and calibrated on recorded winners and losers, and a blind check of the positives.
- The selection is narrow. It covers pre-compaction content decisions only and excludes paralysis, the largest loss class (54/121). The headline result therefore does not cover "did not edit in time" failures.

### Gaps
- The full selection criteria for the 15 points are not in the paste (for example, whether there was a cap per task). Three points come from rich 3278 and two from kubernetes-python 2100.
- The exact seed and serving setup of the replay server (vLLM version used offline) is not stated beyond "served requests".
- The companion notebook and dataset URLs are missing from the paste, and their contents were not verified.

## Q2. Results with numbers, per failure type

### Takeaway
At the failure turns, re-sampling recovered 0/208 correct decisions at T=0.2 and 1/208 at T=1.0. In 6 of the 13 points most samples repeated the exact losing call. Most non-repeating samples either deferred (read or ran a command) or wrote a different wrong edit. Upstream, 112/121 first divergences were model decisions, and 93% of losing sessions had already displayed the fix region.

### Cited Findings
**First-divergence labels (121 losing sessions, 36 "sometimes" tasks)** — [Writeup](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/capability-without-reliability)

| type | losses | description |
|---|---|---|
| paralysis | 54 | read and searched but did not edit in time (37 by call budget, 17 by clock) |
| wrong fix | 31 | same location as winners, different incorrect change |
| scope | 12 | changed fewer or more places than needed |
| wrong place | 11 | edited another file, often after reading the right one |
| verification | 4 | did not run the existing test, or undid a correct change |
| not a decision | 9 | generation never returned (5), edit rejected by tool format (4) |

**Exposure / coverage (pre-registered)**
- Set: 223 losing sessions in the 52 tasks (29 "sometimes" and 23 "never") whose official fix touches code that existed before the fix. These are the 108 losses in the 29 tasks plus all 115 losses of the 23 "never" tasks. A session "saw" the fix region if a tool output displayed the lines the official patch modifies. Result: 208/223 (93%) saw it and 187 (84%) within their first eight calls. Including 9 more losing sessions outside the pre-registered set, 208/232 (90%). All 125 winning sessions in those tasks saw it. In the author's words this "measures exposure, not use". — [Writeup](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/capability-without-reliability)

**Replay results per point (16 samples per cell)** — [Writeup](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/capability-without-reliability)

| point (task, decision) | correct T0.2 | correct T1.0 | repeated losing call (T0.2 / T1.0) |
|---|---|---|---|
| fastapi 14430, wrong place | 0/16 | 0/16 | 12 / 12 |
| fastapi 15589, wrong fix | 0/16 | 0/16 | 0 / 0 |
| rich 3180, wrong place | 0/16 | 0/16 | 0 / 0 |
| rich 4077, wrong fix | 0/16 | 0/16 | 0 / 3 |
| pennylane 7025, wrong fix | 0/16 | 0/16 | 1 / 2 |
| kubernetes-python 2100 (run a), wrong fix | 0/16 | 0/16 | 13 / 13 |
| kubernetes-python 2100 (run b), wrong fix | 0/16 | 0/16 | 6 / 5 |
| harmonica 479, wrong fix | 0/16 | 0/16 | 15 / 11 |
| fastapi 14482, wrong fix | 0/16 | 0/16 | 9 / 7 |
| rich 3278 (run a), wrong fix | 0/16 | 0/16 | 14 / 14 |
| rich 3278 (run b), wrong fix | 0/16 | 0/16 | 0 / 0 |
| rich 3278 (run c), wrong fix | 0/16 | 1/16 | 0 / 0 |
| rich 3480, wrong fix | 0/16 | 0/16 | 14 / 10 |
| **total** | **0/208** | **1/208** | |

- By failure type: the 2 wrong-place points gave 0/64 correct and the 11 wrong-fix points gave 1/352 correct (the single success, rich 3278 run c at T=1.0). The 2 verification points were measurements only, outside the rule set, and their numbers are not reported in the paste. — [Writeup](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/capability-without-reliability) (the per-type sums are my arithmetic from the table)
- Repeats: summing the table gives 84 of 208 repeats at T=0.2 and 77 of 208 at T=1.0. Raising the temperature hardly reduces repetition. — derived from the table in the [Writeup](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/capability-without-reliability)
- The 255 in-rule samples that did not repeat the losing call break down as: 129 deferred the decision (a read or a command), 122 wrote or edited a file in a way the rule judged wrong, 3 made no tool call and 1 was correct. 255 + 161 repeats = 416 = 2 x 208, which is consistent. — [Writeup](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/capability-without-reliability)
- Six winner/loser pairs read by hand show how small the earlier differences can be: "which traceback line the model copied into its first thought; whether grep ... | head -20 listed the right file first; whether a read window stopped 19 lines short of the faulty function." The author says these "illustrate; they do not prove causality." — [Writeup](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/capability-without-reliability)

**Issue-vs-code study (Section 6)**
- Sample of 34 hard and 19 easy tasks, coded with an LLM-assisted reading workflow plus a separate skeptical review pass (one coding per case, no inter-annotator agreement). The issue's description of the symptom matched the code in every case. Its prescription (a suggested fix or name) diverged from the official fix in 23/34 hard tasks and 1/19 easy ones. An issue/repo mismatch was the first divergence in 36/84 losing sessions on hard tasks and 2/41 on easy tasks (Fisher exact p < 0.0001). — [Writeup](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/capability-without-reliability)
- Diagnostic outside the competition rules: given the location and the test contract at the start, the agent solved 3 of 6 tasks it had never solved before (one or two runs each). — [Writeup](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/capability-without-reliability)

### Inferences
- At the content-decision turn the model's distribution is sharply peaked on wrong options, and T=1.0 does not flatten it toward the right one. Where the samples do vary, they spread over other wrong edits or over deferring.
- The 4.2% next-run success for tasks that failed five times concerns whole sessions. It is much higher than the per-turn recovery (about 0.24% at T=1.0), which suggests that the diversity that matters comes from early-trajectory variation, not from the decision turn.

### Gaps
- The Figure 1 grid itself is not captured in the paste; its breakdown appears only in the text.
- Per-point breakdown of deferrals vs wrong edits is not given.
- Results for the 2 measurement-only verification points are not reported.

## Q3. Conclusions about sampling diversity, best-of-N and retries vs changing the context or plan earlier

### Takeaway
The author concludes that "the decision turn is too late to intervene". Re-sampling, prompt rules, instructions inserted at the turn and decision-only LoRA all failed. The approaches with a measured or reported effect act on whole trajectories: independent attempts with selection, and SFT on thousands of verified trajectories.

### Cited Findings
- "In these contexts, failure is not recovered by re-sampling the decision; this is consistent with earlier differences along the trajectory deciding the outcome." — [Writeup](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/capability-without-reliability)
- Second attempt (offline upper bound): pairing two independent recorded sessions per task, a perfect selector would add **+2.0 tasks per 37** on G37. A selector that does not use the official fix adds **+0.8 per 37**. Its rule is to prefer a patch that edits source code, was submitted, and was tested after the last edit, with ties split. — [Writeup](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/capability-without-reliability)
- Budget caveat: "This does not show that two full attempts fit in the competition budget; for the 31B in this harness they do not, and an in-session parallel variant we built ran into the shared call budget." — [Writeup](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/capability-without-reliability)
- Weak verifier: running the existing tests of the edited module flags 19% of losing patches, 7% of winning patches and 20% of official fixes. — [Writeup](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/capability-without-reliability)
- "Seeing is not using": the model displays the right code in most of its failures and did not act on facts placed in its context. "Harness features that turn facts into consequences may fit it better than text." — [Writeup](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/capability-without-reliability)
- Recommendation: report reliability (always/sometimes/never, pass^k [Yao et al., tau-bench]) next to mean pass rate. — [Writeup](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/capability-without-reliability)

**Interventions that did not change the decision (the negative results)**
- Prompt rules: rules about form are followed, but rules about judgement or pacing are not. After a rejected tool call, 440 of 621 retries (71%) repeated the identical call despite an explicit rule against it. Rules to edit by a given call, to check the clock or to think more did not change the measured behaviour. — [Writeup](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/capability-without-reliability)
- Instructions at the decision turn, on a separate set of points, 8 samples per point and channel: (a) a generic warning that issue authors may use wrong names, (b) a neutral repo fact, (c) a concrete instruction derived from the official fix ("the code already calls this X; use it"). They were inserted through the tool output, a user message or the system prompt. Tool output: treated as noise, 0/8 correct in the decisive task. System prompt: 1/8 complied. User message: 4/8. All of these were in one task, and a blind reading rejected all five because the model "switched the name without a reason or claimed the problem statement said so". — [Writeup](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/capability-without-reliability)
- More time: a 10-minute clock instead of 8 (the clock ends about 10% of sessions) scored 0.15 in one submission, within the noise. — [Writeup](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/capability-without-reliability)
- Smaller models: 12B scored 0.05 (3/58) in one submission, against 9 to 14/58 for 31B. E4B solved 0/16 local tasks on which 31B averages about 7.7, including four that 31B always solves. — [Writeup](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/capability-without-reliability)
- Small LoRA (rank 16, loss only on target turns, trained on own model outputs; 20-task panel run twice, compared with 40 base sessions): the decision-turn adapter (121 edits at the paralysis point) solved 3 fewer than base. Its first edit moved from call 12 to call 6, but it then submitted too early. The adapter on 37 winning trajectories from 23 repos solved 18 vs 19 for base. The adapter on 108 sessions (49 tasks, mostly two repos) solved 15 vs 19. — [Writeup](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/capability-without-reliability)
- Why decision-turn training fails: there are "few natural positives to learn from", because at these points the model almost never produces the correct choice itself. — [Writeup](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/capability-without-reliability)

**Volume (third-party, reported in the write-up)**
- As reported from forum thread [6] (discussion/755677): a competitor's SFT on 2,377 verified trajectories raised their local score from about 12 to 17 of 129. Their leaderboard submission did not finish in time. The leaderboard leader confirmed that adapters can score. Another team reported that an adapter slowed each step by about 29%. — [Writeup](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/capability-without-reliability) (thread not fetched by me)
- Author's own volume test: 3,411 open-licence trajectories from NVIDIA Open-SWE-Traces, re-executed in the harness, with loss only on the tool calls. An adapter at 600 of 1,800 training samples scored 7/58 in one public submission, against 0.16 to 0.24 without it. That run used a 6-minute clock (vs 8) and a 2,048-token thinking budget (vs 4,096), so the drop "is not attributable to the adapter alone". — [Writeup](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/capability-without-reliability)

**Limitations stated by the author**
- G37 has 37 tasks and one submission has a spread of about 1.9 tasks, so differences of one or two tasks are noise. The replay covers 13 points in 10 tasks and no post-compaction failures. Judges were written by the authors and the blind reading was done by one author. The issue study is descriptive and LLM-assisted. All numbers concern one model family and one harness. — [Writeup](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/capability-without-reliability)

### Inferences
- Best-of-N built by re-sampling one late step (for example, several edit candidates from the same exploration context) is likely to give near-identical or uniformly wrong candidates on tasks the agent loses. Diversity has to be injected early (in the first thought, search choices or read windows) or come from fully independent trajectories.
- Selection quality is the bottleneck: +0.8 for a heuristic selector against +2.0 for a perfect one on 37 tasks. Existing module tests are a weak discriminator (19% vs 7% flag rate).

### Gaps
- No N>2 attempt curve is reported, and no curve of gain vs number of independent sessions.
- The in-session parallel variant is mentioned without design details or numbers.

## Q4. Implications for "several candidates at temperature" strategies (ours) and where to intervene; portable ideas, ranked

### Takeaway
For a bundle moving to multiple repair candidates with test-based selection, this paper is strong evidence that candidates must differ in trajectory, not only in the final edit sample. It also shows that the selector needs better signals than "existing tests pass". Its evaluation methods (reliability classes, first-divergence labels, exposure metric, exact-context replay) port straight to our judge pipeline.

### Cited Findings
- See Q2/Q3: 0/208 and 1/208 per-turn recovery; +2.0 (oracle) and +0.8 (heuristic) per 37 from two independent sessions; the budget does not fit two full 31B attempts; existing-test flags 19% losing, 7% winning, 20% official. — [Writeup](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/capability-without-reliability)
- Paralysis is the largest first-divergence class (54/121, 37 by call budget and 17 by clock). — [Writeup](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/capability-without-reliability)
- An issue prescription that is wrong (a wrong name or a suggested fix) is a major failure source on hard tasks (23/34). — [Writeup](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/capability-without-reliability)
- 27 fastapi tasks are unpassable in the provided sandbox without inline_snapshot, dirty_equals and pytest-httpbin. — [Writeup](https://www.kaggle.com/competitions/gemma-4-developer-agent-paper/writeups/capability-without-reliability)

### Inferences (ranked portable ideas for our bundle and evaluation)
1. **(Eval, cheap, high value) Check our local sandbox for the missing fastapi test deps** (inline_snapshot, dirty_equals, pytest-httpbin). If they are missing, some dev tasks are unpassable for any patch, which is leakage-in-reverse that makes local scores misleading. Also exclude or flag those tasks in task sets.
2. **(Eval) Report reliability classes and pass^k**, not only the mean. Run each task k>=3 times, then label it always/sometimes/never. With an SD of about 1.9 tasks per 58, one-submission differences of 1 to 2 tasks are noise. This matches our bimodal observation and should gate variant promotion.
3. **(Candidate design) Diversify early, not late.** If we generate several repair candidates, branch before exploration and localisation: different first-thought framings, search strategies or read windows, or independent sessions. Re-sampling the edit from one shared context should be expected to collapse to the same wrong fix, since 6 of 13 points mostly repeated the losing call and T=1.0 barely helped. A sub-agent with its own sampling settings that re-plans from the issue (not from the shared trace) is the declarative-ADK analogue.
4. **(Selector) Do not trust "existing tests pass" as the main selector.** It flags 19% of losers vs 7% of winners. The paper's no-oracle heuristic (edits source, was submitted, tested after the last edit) recovered 40% of the oracle gain. Prefer a reproduction-test signal and treat existing tests as a veto at most.
5. **(Judge codebook) Add "exposure vs use" and first-divergence labels.** Compute mechanically whether a losing trace displayed the gold-patch lines (93% did in this paper). This separates localisation failures from decision failures. It maps to our "incomplete fix / misread spec / over-exploration" labels, with over-exploration corresponding to their "paralysis".
6. **(Prompt) Handle wrong issue prescriptions.** The issue's symptom is reliable, its prescription often is not on hard tasks. Note that a text warning about this inside the context was ignored or misapplied in their test. A skill or step that turns this into an action (for example, verifying that a name suggested by the issue exists in the repo before using it) fits "turn facts into consequences" better than a prompt rule. This is untested in the paper.
7. **(Do not spend effort on)** prompt rules about pacing or judgement, turn-time hints, a longer clock, smaller base models, or small decision-turn LoRAs. All are negative results here. LoRA only showed promise at volume (thousands of verified trajectories, third-party report) and carries a step slowdown of about 29%.
8. **(Advanced eval tool) Exact-context replay** to test whether a fix (prompt or skill change) changes the decision at a recorded failure turn. Check token counts against the logs, write the judge rule before sampling, and read the positives blind. Because it needs GPU serving of the 31B, it is a Kaggle-only experiment for us.

### Gaps
- No evidence on how many candidates (N) are worthwhile within the 12-hour budget. The author says two full 31B attempts do not fit, so our multi-candidate plan must keep within the per-task time.
- Whether early diversification (as opposed to fully independent sessions) captures the +2.0 oracle gain was not tested.
