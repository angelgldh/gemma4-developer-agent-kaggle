# Write-ups 8 ("Two Old GPUs and a Glass Box") and 4 ("Evolving Rewards for RSI via Genetic Optimization")

Source key:
- [W8] = pasted Kaggle page, `data/write_ups/raw/writeup8.md` (Kaggle URL https://www.kaggle.com/w/125981, DOI 10.34740/KAGGLE/W/125981, Radek Maciaszek / rathko, Nov 12 2026, CC BY 4.0)
- [GB] = https://github.com/rathko/kaggle-glassbox (README)
- [GB-repro] = https://raw.githubusercontent.com/rathko/kaggle-glassbox/main/competitions/gemma4-swe-agent/docs/paper-reproduction.md
- [GB-hist] = https://raw.githubusercontent.com/rathko/kaggle-glassbox/main/competitions/gemma4-swe-agent/data/platform-history.csv
- [GB-int] = https://raw.githubusercontent.com/rathko/kaggle-glassbox/main/competitions/gemma4-swe-agent/data/interventions.csv
- [GB-paper] = https://raw.githubusercontent.com/rathko/kaggle-glassbox/main/competitions/gemma4-swe-agent/paper/paper.md (same text as the Kaggle page; adds no upload list)
- [W4] = pasted Kaggle page, `data/write_ups/raw/writeup4.md` (Kaggle URL https://www.kaggle.com/w/125450, DOI 10.34740/KAGGLE/W/125450, Guo Wenhua and NotQuiteZero, Nov 12 2026, CC BY 4.0)
- [RSI] = https://github.com/Guo1012/RSI-evolve (README, in Chinese, read through a fetch summary)
- [RSI-run] = https://raw.githubusercontent.com/Guo1012/RSI-evolve/main/run.py

Caveat: I read the GitHub files through WebFetch, which summarises pages with a small model. The CSV in [GB-hist] came back verbatim. The other GitHub items are summaries, so treat exact wording from them with some caution. I ran no downloaded code.

## (a) Glass Box: thesis, toolkit, dataset, hardware

### Takeaway
The author used two RTX 3090s and the 31B model to double his public score from 7 to 14 of 58 tasks. He says the method mattered more than the score:
- capture every model call through a proxy;
- read failed tasks step by step on a dashboard;
- let an LLM write failure notes after each run;
- size and screen ideas cheaply by replaying captured runs;
- measure the noise of every test with A/A runs.

He released the toolkit as kaggle-glassbox (Apache-2.0, TypeScript on Bun), together with 3,985 task attempts from 197 runs.

### Cited Findings
**Thesis and setup**
- Thesis: "Two RTX 3090s from 2020 were enough to double a Gemma 4 coding agent's public score, from 7 to 14 of 58 tasks." What made the real difference was "seeing inside the agent", turning the "black box into a glass box". — [W8](https://www.kaggle.com/w/125981)
- Model: `gemma-4-31b-it-qat-w4a16-ct`. Each public score corresponds to a solved count out of 58 (0.24 = 14 tasks). — [W8](https://www.kaggle.com/w/125981)
- Hardware:
  - vLLM on two RTX 3090s with a 32k context window, about 8 model calls a minute, and about 3.5 h for a 58-task run locally.
  - The 4-bit weights take about 18 GB.
  - He estimates that the platform runs about 1.6x slower than his local server, so he keeps a margin under the 12 h limit.
  - The home server is an EPYC 64-core machine with 512 GB RAM and 48 GB VRAM, described in a separate Medium article.
  - Teams with no GPU can use Kaggle's L4x4 notebooks.

  — [W8](https://www.kaggle.com/w/125981)
- Starting point: a first upload that "crashed after ten hours". He later moved to a stronger public notebook as his base: Henao, "Budget-Fit Single Agent" (https://www.kaggle.com/code/verracodeguacas/gemma-4-agent-budget-fit-single-agent). His tools carried over unchanged. — [W8](https://www.kaggle.com/w/125981)

**The "factory"**
- An automated loop takes the next idea from a list, runs the tests, reads the results, writes the failure analysis and starts the next test. He approves each upload himself. — [W8](https://www.kaggle.com/w/125981)
- Over 47 days it ran about 880 test runs and over 11,000 task runs. — [W8](https://www.kaggle.com/w/125981)
- The factory is NOT released. — [W8](https://www.kaggle.com/w/125981)

**Toolkit components** ([W8](https://www.kaggle.com/w/125981) §7; [GB](https://github.com/rathko/kaggle-glassbox))
- **Capture** (`wire-tap`): a proxy between the agent and the model records every request and response, with no opt-out. This also makes partial reruns possible.
- **Screen**:
  - `step-replay` replays one captured step with a change.
  - `fork-run` forks a task mid-run on real tools: the proxy replays the first steps exactly, so the real tools rebuild the repository, and then the live model continues with the change.
- **Analyse**: per-task failure notes plus a cross-task summary that groups failures into classes with counts. He used Claude Sonnet; the released version talks to any OpenAI-compatible server, including local Gemma.
- **See**: a local dashboard (`bun run dashboard`, port 8180) shows runs, the steps of each task, and side-by-side version comparisons. There is a static demo at https://rathko.github.io/kaggle-glassbox/.
- **Seal**: `run-end` closes a run with a hash of its artifacts and freezes the score at the moment it is read (`score-reader`, `read-platform-score`).
- **Size**: the `lb` CLI (`lb noise`, `lb aa`, `lb draws`, `lb rescore`) measures re-score noise, A/A false passes and how many runs a decision needs. Example: `bun run lb noise --tasks 50 --rate 0.30`.
- **Demo**: `bun install && bun run demo` runs a mock agent with no GPU and no key.
- **Stack**: TypeScript on Bun 1.3+. The README says "no Python, no telemetry, no hosted service".
- **Scope**: works with any agent that calls an OpenAI-compatible Chat Completions server.

**Not released**
- The factory, the checker of Figure 2 (which flags the step where a patch was submitted untested), and the profile and context views of Figures 3 and 4. — [W8](https://www.kaggle.com/w/125981)
- No agent prompts, task text or submission settings. "What works best now stays private until the competition closes on 2 December." — [W8](https://www.kaggle.com/w/125981)

**Dataset** ([W8](https://www.kaggle.com/w/125981); [GB-repro](https://raw.githubusercontent.com/rathko/kaggle-glassbox/main/competitions/gemma4-swe-agent/docs/paper-reproduction.md))
- Headline: 3,985 task attempts from 197 runs, plus the task sets, the fork ledger, 64 failed ideas and the A/A runs.
- 197 sealed draws, 3,985 (draw, task) rows, 47.3% resolved.
- 1,888 rows have full captures; 1,194 are outcome-only.
- Files under `competitions/gemma4-swe-agent/data/`:
  - `attempts.csv`, `platform-history.csv`, `interventions.csv` (76 rows = 64 interventions + 12 calibrations, each with a verdict and the hypothesis as written before the test)
  - `aa-study.csv`
  - `task-sets.json` (the 129-task local slate, the fast-43 strata, and flaky-10 with its selection rule)
  - `flaky10-*.{csv,json}`, `base-era-*.csv`, `task-solve-rates.csv`, `fork-ledger.csv`, `concordance-rows.json`
- License: Apache-2.0. The writeup page itself is CC BY 4.0.
- Reproducibility: two scripts, `reproduce-paper-numbers.ts` and `community-data.ts`, print every number from the released runs, and `docs/paper-reproduction.md` maps each figure and number to its script.
- Repo snapshot: 7 commits, 1 star. The Kaggle page attaches `kaggle-glassbox-bc5c35d.zip`.

### Inferences
- The local task slate (129 tasks) is the same public dev set we use. His fast-43 and flaky-10 are subsets of it, so his numbers are directly comparable to ours.
- His hardware gives about 3.5 h per 58-task run at about 8 calls/min. That is far more throughput than our ~30 h/week Kaggle quota. The repeat-run counts he recommends (see below) are cheap for him and expensive for us.

### Gaps
- The writeup text does not say which date the base switch happened. From the CSV it is probably 10-28 (see the next section); this is an inference.
- I did not open `task-sets.json`, so the rule for choosing flaky-10 is not quoted here.

## (a) Scores, identical-bytes re-uploads, base-switch band, noise numbers

### Takeaway
Identical bytes re-uploaded four times moved by 2, 2, 3 and 0 tasks. A typical re-score moves about 1.5 of 58 tasks (observed SD 1.46), against 2.9 if every task were a coin flip. After the base switch, almost every upload (0.15 to 0.18) sits inside a ±1.5-task band; only the final 0.24 (14/58) stands out.

His cheap "flaky-10" test promoted 4 of 23 ideas, exactly what luck predicts (4.07). An unchanged version cleared its own bar 20% of the time. He says keeping false passes under 5% needs about 14 baseline runs plus 14 idea runs.

### Cited Findings
**Public score of every upload** (from [GB-hist](https://raw.githubusercontent.com/rathko/kaggle-glassbox/main/competitions/gemma4-swe-agent/data/platform-history.csv); format date variant score (k/58); [pair id]):

| Period | Uploads |
|---|---|
| Sep 25 to Oct 14 | 09-25 V01 0.12 (7) [pair 1]; 09-27 V02 0.05 (3); 09-28 V03 0.05 (3); 09-29 V04 0.05 (3); 09-30 V05 0.06 (4); 10-02 V01 0.08 (5) [pair 1]; 10-04 V06 0.08 (5); 10-05 V07 0.06 (4); 10-06 V08 0.12 (7); 10-07 V09 0.10 (6) [pair 2]; 10-08 V09 0.06 (4) [pair 2]; 10-09 V10 0.06 (4); 10-11 V11 0.08 (5); 10-12 V12 0.06 (4) [pair 3]; 10-13 V13 0.06 (4); 10-14 V12 0.12 (7) [pair 3] |
| Oct 17 to Oct 27 | 10-17 V14 0.05 (3); 10-19 V15 0.03 (2); 10-20 V16 0.01 (1); 10-21 V17 0.06 (4); 10-23 V18 0.03 (2); 10-24 V19 0.08 (5) [pair 4]; 10-25 V19 0.08 (5) [pair 4]; 10-27 V20 0.00 (0) |
| Oct 28 to Nov 10 | 10-28 V21 0.13 (8); 10-29 V22 0.17 (10); 10-30 V23 0.18 (11); 11-01 V24 0.17 (10); 11-02 V25 0.15 (9); 11-04 V26 0.18 (11); 11-05 V27 0.17 (10); 11-06 V28 0.18 (11); 11-07 V29 0.18 (11); 11-08 V30 0.15 (9); 11-09 V31 0.17 (10); 11-10 V32 0.24 (14) |

That is 36 uploads, 32 distinct variants.

**Identical-bytes re-upload pairs** ([GB-hist](https://raw.githubusercontent.com/rathko/kaggle-glassbox/main/competitions/gemma4-swe-agent/data/platform-history.csv))

| Pair | First upload | Second upload | Gap |
|---|---|---|---|
| 1 (V01) | 7 | 5 | 2 |
| 2 (V09) | 6 | 4 | 2 |
| 3 (V12) | 4 | 7 | 3 |
| 4 (V19) | 5 | 5 | 0 |

**Noise statements in the writeup** ([W8](https://www.kaggle.com/w/125981))
- "The two scores in a pair differed by up to 3 tasks, and a typical re-score moves by about 1.5 tasks."
- Figure 1 band: the average score after the base switch, "plus or minus how far the same agent's score moves by chance when it is scored again (about 1.5 of 58 tasks). Uploads inside the band are not clearly different."
- The writeup gives no number for the band's centre.

**Coin-flip comparison**
- "If every task were a coin flip, a re-score would move the score by about 2.9 tasks. The real move is about 1.5 tasks. Many tasks pass every time, and many tasks fail every time. Only the tasks in between add noise." — [W8](https://www.kaggle.com/w/125981)
- The repo's exact figures: observed re-score SD 1.46 against 2.9 binomial (n=58). — [GB-repro](https://raw.githubusercontent.com/rathko/kaggle-glassbox/main/competitions/gemma4-swe-agent/docs/paper-reproduction.md)

**Predicted noise from per-task variances** ([GB-repro](https://raw.githubusercontent.com/rathko/kaggle-glassbox/main/competitions/gemma4-swe-agent/docs/paper-reproduction.md))
- Predicted re-score SD: 1.68 (deterministic) and 1.66 (median resampled, 95% interval 1.32–1.97).
- On the 100 of 129 local tasks that are "gradeable": SD 1.90 (1.62–2.15).
- On another team's slates: predicted flips 8.3 and 14.6, reported 8 and 11. Under a binomial model they would be 33 and 49.

**The test funnel** ([W8](https://www.kaggle.com/w/125981) §5)
1. **Size it.** From captured runs, with no GPU: count the tasks the idea could change if it worked perfectly.
2. **Screen it.** Replay forks on captured states: dozens of options per night.
3. **Small test.** 10 flaky tasks, 3 to 6 runs per idea.
4. **Larger test.** 43 tasks, 2 to 4 runs per idea.
5. **Upload.** Only the survivors.

Before most tests he froze the pass bar and a copy of the version's files.

**Is the small test better than luck?** ([W8](https://www.kaggle.com/w/125981))
- Pass rule: the idea gains one solve per run.
- A useless idea clears that bar 13 to 21% of the time by luck. Of 23 ideas tested, luck predicts about 4 passes, and exactly 4 passed.
- "The test did not show that it can tell good ideas from useless ones. A few real gains can still hide in those 4."
- He then ran one unchanged version 16 times, with the pass rule written down first. "Against itself, it cleared the bar 20% of the time. To keep false passes under 5%, the test needs about 14 runs of the baseline and 14 runs of the idea."
- Figure 7 uses a per-run SD of 1.51 solves (normal model).

**Repo detail on that test** ([GB-repro](https://raw.githubusercontent.com/rathko/kaggle-glassbox/main/competitions/gemma4-swe-agent/docs/paper-reproduction.md))
- 4 of 23 promoted is 17.4%.
- Expected null passes: 4.07 (normal) and 4.38 (exact). P(≥4) is 0.60 and 0.66.
- Drift alone: 14 of 62 A/A comparisons cleared +1, against 10.9 expected.
- FP(4,3) was 13.3–22.5% across six unchanged packages, and 20.0% in the pre-registered A/A study.
- About 2 solves of drift between blocks on flaky-10, against a +1 bar.
- **0 of 5 cheap-stage positives were confirmed later.**
- Effect heterogeneity: Q = 21.0 on 21 df (p 0.46), consistent with no real differences between ideas.
- About 14 draws per idea for <5% false passes (`src/stats/draws-needed.ts`).

**Calibrate before vs audit after**
- "If you build a cheap test, measure its noise first. Run an unchanged version several times, and count how often it 'wins' against itself." — [W8](https://www.kaggle.com/w/125981)
- Metrix187 calibrate a test before they use it (https://github.com/Metrix187/g4-evalkit); "I audit one after use. The two approaches fit together." — [W8](https://www.kaggle.com/w/125981)

**Related noise evidence he cites** ([W8](https://www.kaggle.com/w/125981))
- fjcarmona78 found twenty agent changes inside the noise, and identical bytes scoring 0.18 and then 0.13 (https://github.com/fjcarmona78/gemma4-agent-noise-study).
- Bjarnason et al., arXiv:2602.07150, on randomness in SWE-bench agent evals.
- Miller, arXiv:2411.00640, on adding error bars to evals.
- Ren and Ahn, arXiv:2611.07051, on A/A calibration before using an agent test.

### Inferences
- **Base switch date.** Scores jump from 0.00 (10-27) to 0.13 (10-28) and stay at 0.15–0.18 afterwards, so the switch to Henao's Budget-Fit base is very likely 10-28. Not stated; inferred from the CSV.
- **Band centre.**
  - From 10-28 to 11-10 the mean is 124/12 ≈ 10.3 tasks (≈0.178).
  - Excluding 10-28 it is 116/11 ≈ 10.5.
  - Excluding the last upload (14) it is 110/11 = 10.0.
  - So the band is roughly 8.8–11.8 tasks, i.e. 0.15–0.20 (my calculation).
  - 10 of the 11 uploads from 10-29 to 11-09 sit at 9–11 tasks. They "are not clearly different". The final 14/58 is about +3.7 tasks above the band mean, about 2.5 SD of a single re-score. That is suggestive but still a single upload.
- **Pair spread.** The four pairs have a mean absolute gap of (2+2+3+0)/4 = 1.75 tasks, consistent with a per-upload SD of about 1.5 (the expected |diff| for SD 1.5 is ≈1.69).
- **For our process.** Our own estimate of "~1-2 tasks between identical submissions" matches his. A one-task change on one upload means almost nothing.
- **Budget uploads.** These "scored 0.15 to 0.18, inside the noise", which is the same range as the whole post-switch plateau.

### Gaps
- The writeup never lists the per-upload scores; they come only from the repo CSV. Variant identities are anonymised (V01–V32), with no description of what changed per upload.
- **Possible inconsistency.** The writeup says the first upload "crashed after ten hours", but the CSV's first row (09-25 V01) has score 0.12 (7/58), which is also the "7" that was "doubled". Possibly the crashed upload is not in the CSV. Not resolved.
- The writeup gives no numeric band centre.

## (a) Negative results, findings from traces, and what did not work

### Takeaway
About 180 ideas were tested and most failed. Prompt wording, multi-agent pipelines, budget tweaks, bounded reads and verification rules mostly stayed inside the noise or lost. A LoRA adapter slowed each call by about 15% and solved fewer tasks.

The most useful habit is to count the tasks a perfect fix could change before building it. The noisy edit-tool bug (36% call failures) turned out to be worth about 1 of 58 tasks.

### Cited Findings
**Findings from the captured traces** ([W8](https://www.kaggle.com/w/125981))
- **Call limit vs time limit.** "About a third of task runs hit the call limit, and only about 6% hit the time limit." So he spent calls more carefully and stopped adding rules that cost calls.
  - Repo detail on 2,791 attempts: 55.9% finished on their own, 32.1% hit the call limit, 5.8% the turn limit, 5.7% the time limit.
  - The call-limit share is 26–36% and the time-limit share 2.8–9.2% depending on the test set. — [GB-repro](https://raw.githubusercontent.com/rathko/kaggle-glassbox/main/competitions/gemma4-swe-agent/docs/paper-reproduction.md)
- **Where the time goes.** In early versions, file reads were 44% of context growth, and one slow turn took more than half of a task's time. Model generation was 91% of the time in Figure 3.
- **Output tokens drive time.** Within a run, task time tracks output tokens: typical r = 0.97 over 97 runs. "So fewer output tokens mean faster tasks." The repo gives a median within-draw r of 0.97 (IQR 0.95–0.98), but a pooled r of only 0.24. — [GB-repro](https://raw.githubusercontent.com/rathko/kaggle-glassbox/main/competitions/gemma4-swe-agent/docs/paper-reproduction.md)
- **Context cost.** The issue text entered the context once but was paid for on every turn: 37% of all prompt tokens in one task.
- **Version comparison.** A new prompt with more time (306 s against 245 s) won 13 tasks and lost 1 against a version four days older.
- **Edit-tool bug.**
  - The edit tool failed on 36% of calls (repo: 36.1% of 6,905 `edit_file` calls). The model resent the same broken call "like a stuck key".
  - The captured probabilities showed the model was 93% sure of a single merged token (a backtick fused with a comma). The correct delimiter had 0.15%.
  - Two other teams found the same lost edit argument (Metrix187; dp-pcs, https://github.com/dp-pcs/gemma4-tool-call-reliability).
  - A perfect fix could change "about one in 58" tasks, so he dropped the planned LoRA.

  — [W8](https://www.kaggle.com/w/125981); [GB-repro](https://raw.githubusercontent.com/rathko/kaggle-glassbox/main/competitions/gemma4-swe-agent/docs/paper-reproduction.md)
- **Early-run failure summary** (1 October, 16% solved): 71% of tasks never got a fair run, 37% hitting the local context window and 34% the local time limit. "The platform window is larger, so part of the fix belonged in the test setup." — [W8](https://www.kaggle.com/w/125981)
- **Failure mix in November.** Most failed tasks ended with a wrong fix, and about a third made no edit, so he moved the effort to fix quality. — [W8](https://www.kaggle.com/w/125981)
- **Instrument bug.** For days the analysis read the patch from an empty field and concluded the agent "never lands its fix"; he built remedies for a non-existent problem. "Check your instruments as hard as your agent." — [W8](https://www.kaggle.com/w/125981)
- **Fork fidelity.**
  - A short self-test reproduced 13 of 13 tool outputs byte for byte.
  - A long one, through two context compactions, diverged on 13 to 24 of its 40 to 42 forced steps, because of a random temp path and an ordering bug. The released proxy handles both, but the long test was not rerun.
  - 334 fork rollouts in total, 283 of which replayed every forced step exactly. The repo adds: 66 experiments, and 483 of 3,395 forced steps diverged.

  — [W8](https://www.kaggle.com/w/125981); [GB-repro](https://raw.githubusercontent.com/rathko/kaggle-glassbox/main/competitions/gemma4-swe-agent/docs/paper-reproduction.md)

**Families table** ([W8](https://www.kaggle.com/w/125981))
- Prompt rules: "Most wording changes stayed inside the noise."
- Edit-tool format: "Count the tasks a fix can change before you build it."
- Multi-agent pipelines: "In every matched local test, a pipeline tied or lost to one agent. One pipeline used about 2.4 times the tokens."
- Budget and time: "The call limit binds before the clock does. Budget uploads scored 0.15 to 0.18, inside the noise."
- Thinking and sampling: "Thinking uses the same output budget as the tool call. Leave room."
- Context: "Make the local window match the platform first, or the hardest tasks drop out unseen."
- Fine-tuning: "An adapter slowed each call by about 15% and solved fewer tasks."

**Ledger highlights** ([GB-int](https://raw.githubusercontent.com/rathko/kaggle-glassbox/main/competitions/gemma4-swe-agent/data/interventions.csv), from a fetch summary; verdicts are null, refuted or screen-failed)
- **Budget**
  - Budget-Fit +5/+10/+12% were null; +20% (34 calls, 9.6 min) was refuted.
  - Call budget 40→64 and time 240→300 s were null.
  - Terse replies (<160 tokens/step) were refuted.
- **Context**: disk ledger, STATE breadcrumb, bounded `read_file` (≤80 lines), `run_command` tail -30 and output cap 4096→1024 were all null or refuted.
- **Edit tool**: about 15 variants (worked example, recovery sentence, commit-to-edit, `write_file` for small files, prompt without backtick spans) were null, refuted or screen-failed.
- **Model**
  - "verified-repair pilot adapter, ABBA x2" was refuted.
  - "gemma-4-12b with more test-time compute beats 31b" was refuted.
  - "31B pipeline beats flat 31B" was null.
- **Multi-agent**: judge, investigator contract, schema-only fixer, edit-deadline rule and terminal scribe sub-agent were null or refuted.
- **Sampling**
  - Temperature above baseline was null; thinking cap 1024 was null.
  - "official temp 1.0 beats baseline (51 vs 47–48 of 129)" was refuted.
  - "window 24576 doesn't cost solves" was refuted.
- **Verification**: pre-submit review, running existing tests before submit and a verify protocol were null. Capping the post-edit verify loop was refuted.
- **Prompt**: "public 0.24-lineage prompt beats Budget-Fit on 129x2" was null; "template framework moves platform score" was refuted.

### Inferences
- **Verdict counts.** The summarising fetch counted 66 intervention rows (33 null, 25 refuted, 3 screen-failed). That does not reconcile with the 64 stated in [W8] and [GB-repro]. Count it ourselves if it matters.
- **Overlap with our backlog.** Many of his nulls (verification gates, multi-agent judge/fixer, bounded reads, budget tweaks, LoRA) are ideas we have tried or considered. His evidence suggests we should not expect wins above noise from them on the 31B.
- **LoRA.** His LoRA result supports our decision to defer LoRA, given the ~15% per-call slowdown and fewer solves. The sample is small and the details are unpublished.

### Gaps
- His best configuration ("What works best now stays private until ... 2 December") is not disclosed, and neither are the agent YAML or prompts. So there are no agent-config details beyond "Budget-Fit Single Agent" as the base.
- The LoRA training data, rank and size are not described.

## (a) Portable ideas for our bundle and evaluation process (ranked)

### Takeaway
The most valuable carry-overs are process, not bundle changes:
1. A/A-calibrate our local tests and count our own false-pass rate.
2. Size the ceiling of each idea from traces before building it.
3. Pre-register and freeze the pass bar.
4. Check our instruments (judge and analyzer inputs).
5. Measure call-limit vs time-limit deaths, and output tokens per task.

### Cited Findings (basis for the ranking)
- "Run an unchanged version several times ... count how often it 'wins' against itself." The small test had a 20% self-win rate, and about 14+14 runs are needed for <5% false passes. — [W8](https://www.kaggle.com/w/125981)
- "Count the tasks a fix can change before you build it." — [W8](https://www.kaggle.com/w/125981)
- "I froze the pass bar and a copy of the version's files, so no result could move the bar afterwards." — [W8](https://www.kaggle.com/w/125981)
- The analysis read the patch from an empty field: "check your instruments as hard as your agent." — [W8](https://www.kaggle.com/w/125981)
- The call limit binds more often (about 32%) than time (about 6%); time tracks output tokens (r 0.97 within a run); "Thinking uses the same output budget as the tool call. Leave room." — [W8](https://www.kaggle.com/w/125981); [GB-repro](https://raw.githubusercontent.com/rathko/kaggle-glassbox/main/competitions/gemma4-swe-agent/docs/paper-reproduction.md)
- "Make the local window match the platform first, or the hardest tasks drop out unseen." — [W8](https://www.kaggle.com/w/125981)
- "Treat one upload as a weak signal." — [W8](https://www.kaggle.com/w/125981)

### Inferences (ranked portability, my judgement)
1. **A/A false-pass audit of our task sets** (process, high value, cheap analysis).
   - Re-grade 2–3 identical runs we already have, then compute how often baseline beats baseline by our promotion margin.
   - He found that a +1-solve bar on 10 flaky tasks is no better than chance. If our debug set is similar, its decisions are unreliable.
   - His `lb` tool (`lb aa`, `lb draws`) or its formulas could be read for method; we cannot run it in our Python stack without Bun. Note that we must not run downloaded code without review.
2. **Ceiling sizing before building.** From our traces and judge labels, count the tasks a perfect fix could flip before spending GPU on it. This fits naturally into our LLM-judge `fixable_by` field.
3. **Pre-registered pass rules.** Write the threshold into the variant `NOTES.md` before the run. We already record a hypothesis and target metric; adding a numeric bar and the number of repeats is a small extension.
4. **Variance-aware noise model.** The real noise (SD about 1.5/58) is about half the binomial value because most tasks are always-pass or always-fail. We can estimate per-task pass rates from our repeated runs, which makes the predicted SD and the number of runs needed computable for our slates.
5. **Budget accounting in `analyze_run`.**
   - Report the share of tasks ending on the call limit vs the time limit vs a natural stop.
   - Report output tokens per task and the share of prompt tokens spent re-reading the issue text.
   - His data says output tokens, not tools, drive wall time.
6. **Instrument checks.** Add sanity tests that the judge and analyzer read a non-empty patch field. That is his exact failure mode, and it fits our "tests first" rule.
7. **Bundle-level hints** (weak evidence, mostly nulls):
   - Avoid adding call-costly rules.
   - Leave output budget for thinking plus the tool call.
   - Multi-agent pipelines tied or lost.
   - Verification and pre-submit gates were null.
   - These are hints about what not to spend uploads on, not positive recipes.
8. **Step replay / forking** (high value for him, low portability for us). It needs an OpenAI-compatible proxy in front of vLLM and a local GPU. In Kaggle notebooks we could in principle place a logging proxy in front of vLLM, but this is engineering-heavy.

### Gaps
- I do not know whether the harness lets us interpose a proxy between ADK and vLLM inside the Kaggle notebook. That needs checking against the harness README; it is not covered by these sources.

## (b) Evolving Rewards for RSI: what the paste contains and the setup

### Takeaway
The pasted page holds only the abstract, about 2.9 KB, plus author and link metadata; there is no body, figures or Table 1. The full paper is a .docx attached on Kaggle ("Evolving Rewards for RSI via Genetic Optimization.docx"), which I did not fetch.

The work is not about the SWE agent. It applies rejection-style self-training (LoRA SFT on the model's own best-scoring samples) to Gemma 4 E2B-it on IFEval and GSM8K. A genetic algorithm evolves the reward formula that chooses which self-generated samples to train on.

### Cited Findings
- **Abstract framing.** "Which answers should Gemma learn from when it trains on its own outputs?" The work studies "using earlier training results to revise the rule that selects examples for later runs." A reward formula "determines which answer wins for each prompt and which prompts enter training." — [W4](https://www.kaggle.com/w/125450)
- **Missing body.** The page lists only a .docx project file and the GitHub link (https://github.com/Guo1012/RSI-evolve). The paste contains no body sections, figures or Table 1. — [W4](https://www.kaggle.com/w/125450)
- **Self-training method** ([RSI](https://github.com/Guo1012/RSI-evolve))
  - Sample K = 4 responses per training prompt from the model itself.
  - The reward keeps the highest-scoring response per prompt.
  - Prompts are ranked by their best score and the top `keep_frac` (0.5) are kept.
  - Then LoRA SFT. No DPO or preference method is described.
  - Every evaluation starts from the same base π₀; only adjacent rounds within one inner run share adapter weights.
- **Models and hyperparameters** in `run.py` ([RSI-run](https://raw.githubusercontent.com/Guo1012/RSI-evolve/main/run.py))
  - Models: `"gemma": "models/gemma-4-E2B-it"` and `"qwen": "models/Qwen3-1.7B-Base"`.
  - LoRA: lr 2e-4, 2 epochs; the rank is not in this file.
  - Search: lam_h 0.2, lam_c 0.01, beta 0.5, pc 0.6, p_struct 0.3, eta 0.5, K_sel 2, N 6, E 2, G 4.
  - B_search "= 24 + 4*(2+8) = 64".
- **Budget mismatch.** The abstract says "72 standardized rounds", while the README and `run.py` give a budget of 64. Possibly 64 is the search budget and the rest goes to final selection. Unresolved. — [W4](https://www.kaggle.com/w/125450); [RSI](https://github.com/Guo1012/RSI-evolve)
- **Data splits.** D_train (inner training), D_fit (search fitness), D_sel (final selection), and D_test and D_audit (reporting only). Tests are IFEval (strict prompt accuracy) and a held-out GSM8K subset. — [RSI](https://github.com/Guo1012/RSI-evolve); [W4](https://www.kaggle.com/w/125450)

### Inferences
- **Relevance.** This is research on self-training data selection for a 2B model on instruction following and math. It has no SWE-bench or agent-config results, so its relevance to the competition is mainly as a pattern for LoRA self-training data selection.

### Gaps
- The full paper (the .docx on Kaggle) was not accessible to me. Table 1 with all five conditions, the hardware, wall-clock compute and any limitations section are missing.
- The README reports no numbers.

## (b) Genetic reward evolution, behavioural dedup, auditing, results with numbers

### Takeaway
- **Search.** The method evolves reward genomes (modules, weights, gates, transforms) with crossover, mutation, two fidelity levels, fitness sharing and a MAP-Elites archive.
- **Dedup.** A "behavioural signature" (which prompt-answer pairs a reward selects on a cached batch) found that 38 of 54 genetic proposals repeated an earlier selection, so they need no training.
- **Results.** Full GA got the best observed test scores: 72.7% IFEval and 54.5% GSM8K. That is only +1.5 and +0.2 pp over the correctness-only baseline, from a single final selection, with no variance reported in the paste.

### Cited Findings
**Results and counts in the abstract** ([W4](https://www.kaggle.com/w/125450))
- Search: "crossover combines modules from two parents, mutation changes their structure or weights, and we select survivors using penalized development scores and similarity between formulas."
- Dedup: "Before training, we check whether a new formula selects the same prompt–answer pairs as an earlier one ... using cached responses and no additional model training."
- Audit: "After final selection, we audit whether the chosen reward ranks correct responses above incorrect ones."
- "Of 54 genetic proposals, 38 repeated a previous selection on the screening subset."
- "Among the five Gemma 4 E2B-it conditions in Table 1, full genetic search had the highest observed test scores: 72.7% on IFEval (strict prompt accuracy) and 54.5% on the GSM8K subset. These scores exceeded those for the correctness-only baseline by 1.5 and 0.2 percentage points."
- "At the same budget of 72 standardized rounds, full search scored higher on both tests than random search and the no-crossover ablation. Only the no-crossover run improved on the best initial search fitness."

**Genome and transforms** ([RSI](https://github.com/Guo1012/RSI-evolve))
- A genome is g = (M, w, G, φ): enabled modules (correctness, format, repetition, others), weights, gates and transforms.
- A module can be gated on other modules' raw scores, e.g. length counts only if correctness passes a threshold.
- Transforms: identity, within-group rank, truncated z-score, binarize.

**Fitness** ([RSI](https://github.com/Guo1012/RSI-evolve))
- J = (IF all-constraints-met rate + math accuracy)/2.
- H = (overlong rate + mean(min(1, 2×4-gram repetition)) + unfinished rate)/3.
- Per seed: F = J − λ_h·H − λ_c·(module count). Across seeds: mean(F) − β·std(F).

**Search loop** ([RSI](https://github.com/Guo1012/RSI-evolve))
- Fidelity levels: high fidelity is 2 seeds × 2 rounds × 384 prompts; low fidelity is 1 seed × 1 round × 192 prompts.
- Initial population of 6, including one hand-designed reward plus random legal ones.
- Tournament selection; module-level crossover with probability p_c; mutation of weights and thresholds, structural with probability p_struct; a repair step.
- Elites E = 2.
- Children get low-fidelity evaluation, then the top η fraction is promoted to high fidelity.
- Survival by fitness sharing; a MAP-Elites archive keyed by module count and judge-weight share.
- At most 4 generations.

**Dedup checks on children** ([RSI](https://github.com/Guo1012/RSI-evolve))
- A genome key, plus a sample-selection signature: which prompts and response indices are chosen on the same first-round low-fidelity batch.
- The idea: two formulas with different weights can select identical training data.
- Cache hits still count toward the budget.

**Final selection and audit** ([RSI](https://github.com/Guo1012/RSI-evolve))
- Each method's shortlist is frozen and retrained on independent final seeds.
- g* is the best mean J on D_sel.
- The audit compares responses from π₀ and from each method's first final-seed model on D_audit, all scored by g*. It compares reward change, task-score change and the error rate among high-reward responses, which is the reward-hacking check.

**Compared methods in `run.py`** ([RSI-run](https://raw.githubusercontent.com/Guo1012/RSI-evolve/main/run.py))
- B0: fixed baseline, first manual seed.
- B1: fixed baseline, `manual_b1()`.
- GA: full genetic algorithm, pc 0.6.
- GA-noX: no crossover, pc 0.
- B2: random proposals.
- Five conditions, matching "five ... conditions in Table 1". Which one is "correctness-only" is not stated in the code summary.

### Inferences
- **Compute saved.** 38 of 54 duplicates means about 70% of proposals needed no training. The abstract does not translate this into GPU-hours, and since "cache hits also count toward this budget", the saving shows up as more distinct candidates per budget rather than less total compute.
- **Size of the gain.** +1.5 pp IFEval and +0.2 pp GSM8K are small and come from one test evaluation with no confidence intervals. By the standards of writeup (a), these could easily be noise.
- **Search fitness.** "Only the no-crossover run improved on the best initial search fitness" means the full GA never beat its own initial best on search fitness. Its test lead over the others is therefore not clearly caused by the search.
- **Audit results.** The paste and README give no audit numbers, so whether reward hacking was actually observed or prevented is unreported in what I read.

### Gaps
- Table 1 is missing, including all five conditions' IFEval/GSM8K scores, π₀'s score and the random-search and no-crossover numbers.
- Audit outcomes, compute and hardware, GSM8K subset size, LoRA rank, and any seeds or variance are also missing.
- All of these would be in the .docx on Kaggle, which I did not fetch.

## (b) Portable ideas (ranked) and links

### Takeaway
There is little direct portability, since this is a self-training study on a 2B model with no ADK agent. Two ideas transfer:
1. Behavioural dedup: compare candidate changes by what they actually select or do on cached data before spending compute.
2. A post-selection audit that checks whether the chosen scoring rule ranks correct outputs above incorrect ones.

Both matter only if we revive LoRA self-training on our own agent trajectories.

### Cited Findings
- Code: https://github.com/Guo1012/RSI-evolve (files: README.md, `__init__.py`, backend.py, data.py, final.py, genome.py, inner.py, primitives.py, run.py, search.py). Full paper: .docx attached to https://www.kaggle.com/w/125450. — [W4](https://www.kaggle.com/w/125450); [RSI](https://github.com/Guo1012/RSI-evolve)
- The signature identifies "redundant proposals from the examples they select, using cached responses and no additional model training." — [W4](https://www.kaggle.com/w/125450)
- The audit checks "whether the chosen reward ranks correct responses above incorrect ones", including the error rate among high-reward responses. — [W4](https://www.kaggle.com/w/125450); [RSI](https://github.com/Guo1012/RSI-evolve)

### Inferences (ranked, my judgement)
1. **Behavioural dedup of agent variants.** Before a GPU run, check whether a prompt or skill change actually alters agent behaviour on cached steps, e.g. replaying captured turns as in (a). If it does not, skip it. This is the same idea as Glass Box's "size it / screen it".
2. **If we do LoRA self-training on our own trajectories:**
   - Treat the trajectory-selection rule (resolved by hidden tests? patch compiles? short trace?) as the thing to tune.
   - Dedup rules by the set of trajectories they select.
   - Audit that high-scoring trajectories are actually correct, i.e. not test-file edits or empty patches. This is the reward-hacking analogue for our task.
3. **Penalising complexity and variance** in a selection score (λ_c·modules, β·std across seeds) is a reasonable pattern for choosing between variants under noise.
4. **The genetic search itself** has low portability: it needs many training runs and a cheap inner loop that we do not have on 30 h/week of Kaggle GPU.

### Gaps
- Whether any of this was tried on the SWE agent task: not mentioned in the paste or the README.
