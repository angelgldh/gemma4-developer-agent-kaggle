# K Prize 1st place: what the code actually does (read 2026-11-20)

Sources read: Kaggle notebook `arc144/custom-agentless-fork` (orchestration) and its dataset `arc144/custom-agentless-cot`
(a fork of Agentless 1.5; his changes = the 5 commits after upstream `35ab2a6`). The write-up page itself did not load
for automated reading (rendered with JavaScript). Read as data only; nothing was run. Downloaded copies stay in the
scratchpad, not in the repo.

## Setup
- 4x L4: Qwen2.5-Coder-32B (Q8, llama.cpp) on 2 GPUs + two QwQ-32B (Q4, reasoner) on 1 GPU each, all in parallel.
- Sampling: temperature 0.8, top_p 0.9, min_p 0.01, top_k 40; "greedy" = temperature 0.
- Limits: 10 min per task, 22 h global; returning no patch (skip) was rewarded by the K Prize metric.
- Knobs: FINE_GRAIN_NB_SAMPLES=2 (line-level location samples), REPAIR_NB_SAMPLES=3 (per location), TEST_NB_SAMPLES=3.

## Pipeline per task (no agent loop: ~10-15 single-shot LLM calls, Python does everything else)
0. **Repo structure built once**: nested dict, files -> classes/functions with line ranges (reused by every step).
1. **Pick existing tests (P2P)**, greedy: prompt shows the test-only tree, model returns <= 5 test files.
   None -> skip.
2. **Test context**, greedy: skeletons of those test files (bodies replaced by `...`), model picks the functions /
   classes useful "as examples when creating new unit tests" -> their code becomes `related content`.
3. **Reproduction tests**: Coder writes 3 (greedy + 2 sampled) WITH the related content; each QwQ writes 2 without.
   Format: standalone script that prints exactly one of `Issue reproduced` / `Issue resolved` / `Other issues`
   (one-shot example in the prompt; "treat it like a unit test someone would add"; no internet; mock data).
   Keep the tests that print `Issue reproduced` on the original code. None -> skip.
4. **Localization, three levels**:
   - files, greedy: tree of non-test `.py` files (names only), <= 5 files;
   - elements, greedy: compressed skeletons (libcst: function bodies -> `...`), model lists `class:` / `function:` /
     `variable:` entries ("all locations that need inspection or editing", related globals included);
   - lines, sampled x2: code of the chosen elements with line numbers, model gives `line:` / `function:` entries.
5. **Repair**: per location sample, 3 SEARCH/REPLACE samples (first greedy) -> ~6 candidates. Prompt: "first localize
   the bug (or bugs), then generate SEARCH/REPLACE edits"; "some issues need multiple edits in different files ...
   provide all the edits needed but ONLY edits that are NECESSARY". Candidates that do not apply (dry run) are dropped.
6. **Selection**: apply each candidate, run every kept repro test, count `Issue resolved`; order by that count.
   Then P2P: the first candidate whose failures/errors do not exceed the baseline and passes do not drop. Else skip.

## What is different from what we run (v4c / v5 / v6)
- Test examples come from the **repo's own existing tests** (picked in steps 1-2), not from hidden tests. This is the
  legitimate answer to "feed the model examples of the tests it needs": available at inference, task-specific.
- The test reports its own outcome in 3 states; `Other issues` separates setup errors from a real reproduction.
- Localization never shows raw files until the last level: tree -> skeleton -> numbered code of a few elements.
  Our agent greps and reads whole regions (explore_over_exploration is now our top miss label).
- Greedy for every "pick" step, sampling only where diversity helps (line locations, repairs, tests).
- Diversity comes from several samples of the same prompt (and a second model family), not from different prompts.

## Constraints for us
- Declarative ADK only: each step must be an LlmAgent (SequentialAgent / ParallelAgent), deterministic work in skill
  scripts (tree, skeletons, applying/testing candidates, P2P). To verify before building: per-agent temperature in our
  harness, `output_key` handoffs, and how many single-shot stages fit 6 min on 31B.
- Skipping scores 0 here: every task still submits its best candidate.
