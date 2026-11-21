# Write-up 6: "What Moves a Gemma 4 Coding Agent? Pre-registered A/B tests, failure anatomy and leaderboard noise" (tammamalasha, Paper Track, Nov 11 2026)

Primary source: the page text the user pasted into `data/write_ups/raw/writeup6.md`. The write-up itself is at https://www.kaggle.com/w/124353 (DOI 10.34740/kaggle/w/124353, CC BY 4.0). Below, [W6] means that page, read from the paste. The only external check made was vLLM PR #41991, which the write-up cites as [23]. Section numbers (§) refer to the write-up.

Headline (abstract, [W6]): "No change we made to a Gemma 4 coding agent measurably improved solves, and the tools and skills we offered went mostly unused." The paper is about method and diagnosis. It does not present a winning recipe.

## Q1. Setting, control bundle and method (how the A/B tests were run)

### Takeaway
Every A/B test is a pre-registered, paired, within-task comparison of one change against a fixed control. Each test is judged first on the mechanism the change targets, then on whether the model actually used the change, then on guards (solves ≥ control − 2, a time bound, no crashes). Solves are the primary metric only for four tests that have no single target mechanism (marked †).

### Cited Findings
**Setting**
- Tasks: real issues in four Python repos (fastapi, rich, requests, httpx). A task is solved when all its hidden FAIL_TO_PASS and PASS_TO_PASS tests pass — [W6](https://www.kaggle.com/w/124353)
- Hidden set: "≈ 120 tasks, one run, 12 h limit, 4 × L4". Public leaderboard: 58 tasks, with scores "k/58 truncated to two decimals" — [W6](https://www.kaggle.com/w/124353)
- Serving: vLLM 0.19.1, 32,768-token context, gemma4 tool parser. Harness versions: swegemma 0.2.11, adk-submission 0.2.13. Models: Gemma 4 31B and E4B, QAT W4A16 — [W6](https://www.kaggle.com/w/124353)

**Control bundle**
- Control: "one single-agent bundle per model: shell, file tools and three code-graph tools (graph and embeddings provided); 28 calls, 8 minutes per task" — [W6](https://www.kaggle.com/w/124353)
- Dev data: the 129 tasks. A "gold file" is any file the reference patch changes — [W6](https://www.kaggle.com/w/124353)

**Local grading environment**
- An independent audit [3] found only 68 of 129 tasks valid in stock Kaggle images — [W6](https://www.kaggle.com/w/124353)
- The author built an environment on public wheel and Python datasets [12, zbigniewkirchner] with per-task version pins. It "passes 127 of 129 reference patches" and "rejects a no-op patch on 125 of those". Re-grading 224 agent patches flipped none. The four other tasks are excluded — [W6](https://www.kaggle.com/w/124353)

**Method (§3)**
- "No A/B rule was changed after its data were seen." Each test has a dated pre-registration that fixes the question, arms, panel, primary metric, use check, guards and verdict table — [W6](https://www.kaggle.com/w/124353)
- One change per arm. Coupled parts are declared as confounds — [W6](https://www.kaggle.com/w/124353)
- Pairing: "all arms of a task run back to back on one server, arm order rotated per task" — [W6](https://www.kaggle.com/w/124353)
- Mechanism test: the arm/control ratio must clear a preset bound, and "a one-sided within-task permutation test (20,000 shuffles) gives p ≤ 0.05". A re-analysis without the most influential task must agree — [W6](https://www.kaggle.com/w/124353)
- Why mechanism first: "30 tasks × 2 runs detect a +2/30 change only 24% of the time" — [W6](https://www.kaggle.com/w/124353)
- Verdicts: candidate (mechanism passes, change used, guards hold), drop (mechanism fails although the change was used), uninformative (change not used) — [W6](https://www.kaggle.com/w/124353)

### Inferences
- This is close to our process (one change per variant, a fixed control, a dev set). It adds four things we lack: written pre-registered decision rules, arm-order rotation on one server, a per-change "use check", and a mechanism metric in place of the solve count.
- The 24% power figure (30 tasks × 2 runs, +2/30 effect) implies our 24-task bimodal dev set is also badly underpowered for solve-count decisions.

### Gaps
- The exact control prompt and the file/shell tool list are not given beyond the line quoted above.
- The paste does not give the control's sampling settings (temperature, top_k) or its thinking budget for 31B or E4B.
- Pre-registrations, runner notebooks, per-run data and scripts are promised "after the final deadline (2 December 2026)". They are not available yet.

## Q2. Every A/B test: knob, n, effect, significance, verdict

### Takeaway
"No change beat the control beyond run-to-run noise." Optional additions (a skill, graph tools) were almost never used. The one change that forced use (a skill as E4B's only edit channel) moved the failures into the call format and made solves worse.

### Cited Findings
Results table (§5), newest first, quoted from [W6](https://www.kaggle.com/w/124353):

| Model | Change vs control | Knob type | Panel × runs | Mechanism (arm vs control) | Used? | Solves (arm vs control) | Verdict |
|---|---|---|---|---|---|---|---|
| E4B | edit tools replaced by a forced skill | tools/skills | 30 × 2 | failed edits 93 vs 72, p 0.86 | 58/58 editing runs | 7 vs 10; empty patches 17 vs 7 | drop |
| 31B | thinking budget halved | thinking | 30 × 1 | run time 0.94×, p 0.17 | n/a | 14 vs 14 | drop |
| 31B | "never repeat a failed call" line | prompt | 30 × 1 | repeated calls 1.87 vs 0.50 per run | n/a | 11 vs 14 | drop |
| 31B | batch-read skill + 1 line | skill + prompt | 21 × 1 | read-only calls 16.3 vs 17.1, p 0.30 | 2/22 runs (21 paired) | 10 vs 11; timeouts 5 vs 1 | not used |
| 31B | 3 unused graph tools removed | tools | 21 × 1 | compactions 1.19 vs 1.29, p 0.38 | n/a | 9 vs 11 | drop |
| E4B | graph-tool ban lifted | tools | 30 × 2 | — | 2/60 runs | 14 vs 11 (permutation p 0.28) | uninformative † |
| E4B | T 1.0, top_k 64 | sampling | 30 × 2 | — | n/a | 10 vs 12 | drop † |
| E4B | BM25 file-finding skill | skill | 30 × 1, arm twice | — (fastapi correct-file edits 3 → 8 of 13) | yes | 6 and 5 vs 7 | drop † |
| 31B | a public compound bundle | whole bundle | 36 × 1 | — | n/a | 12 vs 8 (McNemar p 0.22) | drop † (preset: net +5) |

- "† Judged on solves against a preset margin. Six earlier single-run arms were nulls within one solve." The paste does not describe those six arms — [W6](https://www.kaggle.com/w/124353)
- A further E4B test in §4.2: a larger thinking budget (8,192) "showed no detectable effect on E4B solves in two paired runs (net −2, +4)". E4B "never wrote more than about 1,950 tokens per call, so the extra budget went unused" — [W6](https://www.kaggle.com/w/124353)
- The pattern, in the author's words: "When a change asks the model to do something new (call a skill, use a tool), it mostly carries on as before. Forcing the channel got full use but moved the failures into the call format (section 4.6), and a line forbidding repeated calls came with more of them" — [W6](https://www.kaggle.com/w/124353)
- How to read the verdicts: "These tests are decisions, not effect estimates: on 17–36 tasks, 'drop' rules out only a large gain. The firmer findings are counted over hundreds of calls or runs (use rates, parser hangs, edit-format failures)" — [W6](https://www.kaggle.com/w/124353)
- Some ideas are deliberately left out: "Completed tests, newest first (ideas still in play are withheld)" — [W6](https://www.kaggle.com/w/124353)

### Inferences
- **Thinking budget (31B, halved):** run time fell to 0.94× with no change in solves (14 vs 14). Halving the budget saved little time and cost nothing. This is weak evidence that the 31B thinking budget is not a strong lever in either direction.
- **The "never repeat a failed call" prompt line backfired:** repeated calls went from 0.50 to 1.87 per run, and solves from 14 to 11. This is a cautionary data point for "don't do X" prompt rules.
- **A batch-read skill raised timeouts** (5 vs 1) while barely being used. Adding a skill can cost time even when the model ignores it.
- **Removing unused graph tools** did not reduce context compactions much (p 0.38). Tool-schema bloat was not shown to matter.
- **The public compound bundle** scored 12 vs 8 on 36 tasks, but missed its preset bar of net +5 (p 0.22). That is +4, which is directionally positive but not significant.
- Effect sizes are not given as CIs. Only p-values and raw counts are reported, and for several rows only counts.

### Gaps
- The paste does not identify which public compound bundle was tested.
- The baseline thinking budget for 31B is not stated, so "halved" cannot be converted into tokens.
- The paste does not describe the six earlier single-run null arms, or the BM25 skill's implementation.
- The control's sampling settings are not given, so it is unknown what "T 1.0, top_k 64" changed from.

## Q3. Failure anatomy: taxonomy, counts, how measured

### Takeaway
Failures cluster in three places: the tool-call parser interface (both models), localisation (E4B), and commitment/fix-writing on large fixes (31B). 31B usually sees the right file, but about half of its failed patches touch no gold file. What predicts a 31B solve is the size of the reference fix.

### Cited Findings
**How measured:** "Counts come from saved traces; runs of one task are not independent, and correlations are not causal." Labels in §4.5 use gold files only — [W6](https://www.kaggle.com/w/124353)

**Parser hazard 1: list arguments can hang the server (§4.1)**
- Method: the vLLM 0.19.1 argument parser was run on 1,500 randomly perturbed copies of each call shape (1–3 character edits to brackets, quotes, separators or string delimiters). "Hung" means no return within 0.3 s; three realistic cases still looped after 5 s — [W6](https://www.kaggle.com/w/124353)
- Hang rates: 28.4% for get_code_subgraph with a list of 2 nodes, 21.5% for a skill call with a list argument, 0.5% for edit_file (3 strings), 0.2% for one string argument. The author notes these rates show that the parser can hang, not how often it does in real traffic — [W6](https://www.kaggle.com/w/124353)
- "The parser runs on the API server's event loop, so one hang stalls every later request; in the scorer that would be a timed-out submission." The trigger is a `]` inside a list element that is not wrapped in the string delimiter (for example `"list[str]"` copied from an issue). Agents rarely call the list-typed graph tool: "0 of 1,516 public runs [8]" — [W6](https://www.kaggle.com/w/124353)
- Upstream confirmation: vLLM PR #41991 fixes an infinite loop in `_parse_gemma4_args` / `_parse_gemma4_array`, caused by missing zero-progress guards and by a nested-array bracket counter that did not skip string contents. It was merged to main on May 8, 2026 (commit dbd86a6). The PR page does not name a release version — [vLLM PR #41991](https://github.com/vllm-project/vllm/pull/41991)

**Parser hazard 2: closing-delimiter slip in 31B edits (§4.4)**
- "44% of 31B's edit calls were rejected because one string argument swallowed the next." In 72 traced runs, 179 of 411 edit_file calls lacked old_string. In all 179, the model opened the string with `<|"|>` but closed it with a backtick, so the parser read on into the next argument — [W6](https://www.kaggle.com/w/124353)
- The slip is concentrated: 13 of 72 runs (18%), in bursts on the same tasks across arms. E4B slipped only 10 times in more than 1,000 edits — [W6](https://www.kaggle.com/w/124353)
- The cause, as found independently by emamira02 [5]: the chat template lists tool parameters in sorted order, the model emits them in that order, and the gemma4 parser ends a string only at its delimiter token — [W6](https://www.kaggle.com/w/124353)

**Parser hazard 3: nested arguments get lost (E4B, §4.6)**
- With a search-and-replace skill as E4B's only edit channel, there were 220 calls. Of these, 25% arrived without the skill name, 16% with empty args, and only 18% succeeded. Failed calls numbered about 180 in total. Empty patches rose from 7 to 17 — [W6](https://www.kaggle.com/w/124353)
- With E4B's flat edit_file calls, failures were about unmatched text (71 of 72 failures), not format — [W6](https://www.kaggle.com/w/124353)

**E4B localisation (§4.2)**
- 0 of 37 runs whose patch missed every gold file were solved, against 25 of 83 (30%) runs that touched one — [W6](https://www.kaggle.com/w/124353)
- A reported copying bug of quantised E4B [10] matched 0 of 417 failed edits — [W6](https://www.kaggle.com/w/124353)

**31B localisation versus a directed grep (§4.3)**
- 31B: 73 tasks; agent hit@1 0.72 vs grep top-1 0.30; agent hit@5 0.91 vs grep top-5 0.71. Difference at 5: +0.20 (95% CI +0.09 to +0.32) — [W6](https://www.kaggle.com/w/124353)
- E4B: 30 tasks; hit@1 0.55 vs 0.13; hit@5 0.69 vs 0.63. Difference at 5: +0.05 (−0.15 to +0.25) — [W6](https://www.kaggle.com/w/124353)
- 161 of 177 failed 31B runs (91%) named a gold file, but only 61 of 116 failed runs with a patch (53%) edited one — [W6](https://www.kaggle.com/w/124353)
- 31B solve rate by reference-fix size: 77% when the fix changes ≤ 10 lines, 41% at 11–20 lines, and 0 of 27 runs above 80 lines — [W6](https://www.kaggle.com/w/124353)

**31B failure taxonomy (§4.5)**
- 131 31B runs whose final patch was saved: 54 solved, 77 failed — [W6](https://www.kaggle.com/w/124353)

| Failure category (31B) | Count of 77 |
|---|---|
| Edited a gold file cleanly but wrongly | 24 |
| Tried edits only on other (non-gold) files | 19 |
| Changed a gold file after a failed edit to it | 14 |
| Made no edit attempt | 8 |
| First tried a gold-file edit only after the 28 calls ran out ("too late", split off post hoc, declared) | 8 |
| Had a gold-file edit rejected and never applied | 4 |

- The 16 no-edit and too-late runs (12.2%) "are not a localisation failure". 15 had read the gold file with 8 or more calls left, 14 within their first four calls. They "then kept reading until calls (10) or the 8-minute clock (5) ran out." Their fixes are large: median 62 changed lines, 80% multi-file (solved runs: 3 lines, 15% multi-file) — [W6](https://www.kaggle.com/w/124353)

### Inferences
- Mapping to our codebook (our labels; the mapping is ours, not the author's):
  - "Edited gold cleanly but wrongly" (24) ≈ incomplete fix or misread spec.
  - "Edits only on other files" (19) ≈ wrong localisation.
  - "No edit / too late" (16) ≈ over-exploration plus call cap or timeout. The author's evidence suggests this group is caused by large, multi-file fixes, not by missing the file.
  - The parser-level classes (delimiter slip, list-argument hang, lost nested args) are probably absent from our codebook. A judge reading traces could mislabel an edit rejected for format as an "incomplete fix" or a "tool misuse".
- The fix-size finding (0 of 27 runs above 80 lines) suggests a ceiling: extra budget or exploration will not rescue tasks with large reference fixes for 31B.

### Gaps
- No time-per-task distribution or average duration is given, beyond the 8-minute cap and the timeout counts.
- It is not stated whether the delimiter-slip runs were later solved after retries, beyond the "changed a gold file after a failed edit" category.

## Q4. Leaderboard noise: how measured, magnitude, implications

### Takeaway
One public 58-task reading of a 31B bundle has a same-bundle SD of about 1.7 tasks (about ±3.3 tasks at 95%). Telling apart bundles that differ by 2 tasks with 80% power needs about 12 readings per bundle. The author's best leaderboard reading (14/58) was luck: resubmitted unchanged, it read 8 and then 9.

### Cited Findings
- **Model:** a beta-binomial fitted to local tasks run several times under no-effect arms (142 31B runs, 78 tasks). It gives ρ = 0.68 (90% CI 0.51–0.85), the share of outcome variance fixed by task identity — [W6](https://www.kaggle.com/w/124353)
- **Formula:** SD per reading = √(58 · μ · (1 − μ) · (1 − ρ)) = 1.69 tasks (1.16–2.09), at μ ≈ 11/58 — [W6](https://www.kaggle.com/w/124353)
- **Empirical checks:**
  - The author's own leaderboard re-readings give 2.18 (1.5–4.6; 5 df), and 1.66 (1.2–2.7; 9 df) when pooled with [9] (Rodrigues).
  - An independent public table of repeated readings of identical file sets [25, dariushafshar "Public Config Draws"] gives 1.56 (1.26–2.07; 23 df, six file sets, 29 readings; the author's computation). The author notes "public notebooks are a selected sample."
  - — [W6](https://www.kaggle.com/w/124353)
- **95% range:** "One public reading of a 31B bundle moves by about ±3.3 tasks (95%) on its own" — [W6](https://www.kaggle.com/w/124353)
- **Power:** at SD ≈ 1.7, a 2-task difference with 80% power needs about 12 readings per bundle; 6 readings give about 50% — [W6](https://www.kaggle.com/w/124353)
- **Worked example:** a variant scored 14/58 (the best reading), yet locally its skill ran in only 2 of 22 runs. Resubmitted unchanged it read 8, then 9. The base bundle read 10 and 9. The 14 is "the only one of our 12 readings outside the luck range, and chance alone predicts 0.6" — [W6](https://www.kaggle.com/w/124353)
- **Local twin runs:** two identical copies of a 31B bundle, run side by side, solved 14 and 17 of 30 tasks and disagreed on 9 tasks (about 7 predicted for this panel of mostly sometimes-solved tasks) — [W6](https://www.kaggle.com/w/124353)
- **Collapse:** one E4B zip read 5 and then 0 of 58, "which run noise does not explain". The author suspects a scorer-side stall (the §4.1 parser hang) and left the pair out of the estimates — [W6](https://www.kaggle.com/w/124353)
- **Caveats:**
  - The local arms are near-identical, not identical, so 1.7 may be slightly high.
  - ρ is assumed to carry over from a local solve rate of about 0.33 to a public rate of about 0.19.
  - — [W6](https://www.kaggle.com/w/124353)

### Inferences
- This matches and sharpens our own estimate of "~1-2 tasks". In concrete terms, SD 1.7 means a single leaderboard delta of ±3 between two of our bundles is consistent with no difference. With 1 submission per day, 12 readings per bundle is impossible, so leaderboard readings should not drive selection.
- The ρ = 0.68 figure is reusable: our own paired local reruns could estimate ρ on our panel the same way.
- A 0/58 reading signals a stalled scorer, not a bad agent. That is worth watching for in our submissions.

### Gaps
- Figure 1 (the 12 public readings) is not in the paste; only its caption is.
- The paste does not give the public solve rate of 31B for each of their bundles beyond μ ≈ 11/58.

## Q5. Time per task, 12 h fit, timeouts

### Takeaway
The control used 28 calls and 8 minutes per task. The paper reports timeouts only as counts inside arms. It gives no 12-hour wall-clock analysis, but it flags that a parser hang in the scorer would make a timed-out submission.

### Cited Findings
- Control budget: 28 calls, 8 minutes per task — [W6](https://www.kaggle.com/w/124353)
- Batch-read skill arm: timeouts 5 vs 1 for control (21 tasks) — [W6](https://www.kaggle.com/w/124353)
- 31B no-edit and too-late runs ran out of calls (10) or the 8-minute clock (5) — [W6](https://www.kaggle.com/w/124353)
- Halving the 31B thinking budget reduced run time to 0.94× of control (p 0.17) — [W6](https://www.kaggle.com/w/124353)
- A single hang "stalls every later request; in the scorer that would be a timed-out submission" — [W6](https://www.kaggle.com/w/124353)

### Inferences
- 8 min × about 120 tasks = 16 h if every task ran to the cap. A per-task cap of 8 min is safe within 12 h only if tasks run concurrently or most finish early. The paper does not say which. Our own previous timeout over 12 h suggests checking the concurrency assumption.

### Gaps
- No average or median time per task, no concurrency setting, and no total wall-clock for a full hidden-set run are reported.

## Q6. Final configuration, what moves results and what does not

### Takeaway
The paper reports no "final winning configuration". Its baseline is the control: single agent, shell + file tools + 3 graph tools, 28 calls, 8 min. Nothing tested moved solves beyond noise. The things shown not to help are prompt prohibitions, optional skills or tools, forced skill channels, sampling changes, thinking-budget changes and a public compound bundle. What does matter, by the paper's evidence, is avoiding parser-hazard tool shapes (list and nested arguments) and keeping fixes small.

### Cited Findings
- "No change beat the control beyond run-to-run noise" — [W6](https://www.kaggle.com/w/124353)
- Advice to other teams (§7):
  - "Check use first: log the calls a change should cause before asking whether it helped. A null on an ignored change says nothing about the idea."
  - "Audit the serving layer. Run the real tool parser on the shapes your tools produce; one broken list argument may cost a whole submission. Prefer flat string arguments."
  - "Do not select on leaderboard readings… use paired local runs."
  - — [W6](https://www.kaggle.com/w/124353)
- Related-work note: stronger agents also fail mostly after reaching the right code [21], and published remedies "steer actions online [20, 22], which a bundle cannot" — [W6](https://www.kaggle.com/w/124353)
- Limitations: all local runs use the 129 dev tasks; the hidden set "was reportedly curated"; the local sandbox differs from the scorer's; all bundles are variants of one prompt family — [W6](https://www.kaggle.com/w/124353)
- Further work exists that the paper does not show: "ideas still in play are withheld" — [W6](https://www.kaggle.com/w/124353)

### Inferences
- The author's submitted final bundle is not disclosed. Readers should not take the control as the submitted config.

### Gaps
- Final submission choice and its private score are not given (the deadline is Dec 2).

## Q7. Portable ideas for our bundle and experiment process (ranked)

### Takeaway
The most valuable imports are cheap diagnostics: a parser fuzz of our own tool and skill call shapes, a delimiter-slip counter in trace analysis, and a use check per variant. After those comes adopting the mechanism-first, pre-registered decision rule and the beta-binomial noise model in place of leaderboard deltas.

### Cited Findings
The evidence for each idea is in Q2–Q4 above, all from [W6](https://www.kaggle.com/w/124353) and [vLLM PR #41991](https://github.com/vllm-project/vllm/pull/41991).

### Inferences
These rankings are mine, based on cost versus expected value for our setup.

1. **Audit our skill and tool argument shapes for list or nested-object arguments.** Make skill helper-script arguments flat strings. A list argument hung the 0.19.1 parser in 21.5% of perturbed skill calls, and one hang can stall the whole scorer run. This could also explain any unexplained 12 h timeout or 0-score reading. We can check our bundle's skill call schemas locally without a GPU, by running the parser on perturbed strings, if the 0.19.1 parser is in our harness venv.
2. **Add parser-level failure labels to our LLM-judge codebook:**
   - "edit rejected: delimiter slip / old_string missing" (31B, 44% of edit calls in their traces)
   - "nested args lost"
   - "parser hang/stall"
   Also add a deterministic fact check: count edit calls with a missing old_string. This separates interface failures from "incomplete fix".
3. **Add a use check to every variant's NOTES.md and to analyze_run.py.** Count the calls the change should cause (skill invoked? tests-first routine actually run?), and label the variant "uninformative" if the change was unused. Our step skills and tests-first routine are exactly the kind of change the paper found the model ignores (2 of 22, 2 of 60).
4. **Use a mechanism-first primary metric with a within-task permutation test.** Examples are repeated calls, read-only calls before the first edit, compactions and time. Use solves only as a guard (≥ control − 2). On a 24-task panel, solve-count decisions are about 24%-powered.
5. **Pair and rotate arms on one server per task** to remove server-state confounds.
6. **Do not add "never do X" prompt lines without measuring the targeted behaviour.** Their "never repeat a failed call" line tripled repeated calls.
7. **Expect little from thinking-budget or temperature knobs on 31B.** Halving the budget gave 0.94× time and the same solves. Expect little from optional skills or tools as well. A budget cut may still be useful as a time-safety measure, since it cost no solves.
8. **Fix-size ceiling.** 31B solves 0 of 27 runs with fixes over 80 lines, and the no-edit/too-late group had a median of 62 lines. A "commit early on large fixes" prompt or skill might target that group (16 of 77 failures). This is untested by the author, and given finding 6, it should be checked with a use check.
9. **Estimate ρ on our own reruns** with the beta-binomial and compute our SD per reading. Treat any single leaderboard difference below about 3–4 tasks as noise. Spend our 2 final submissions on the local paired winner, not on the leaderboard maximum.
10. **Grading-environment validity check.** They pass 127/129 reference patches, reject no-op patches on 125, and re-grading 224 patches flipped none. We could replicate this as a self-check of our local harness, if we have not already.

### Gaps
- The author's per-run data and pre-registrations, which would let us copy exact thresholds, are not released until after Dec 2, 2026.
- The public fuzz notebook ("Gemma4 tool parser hang fuzz (vLLM 0.19.1)") is listed under Project Links, but the paste gives no URL. It was not fetched.
- It is unconfirmed whether the competition scorer's vLLM 0.19.1 includes the PR #41991 fix (merged May 8, 2026). The write-up implies it does not.
