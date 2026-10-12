# IFEval / GSM8K Case Study — Results and Status

**Date:** 2026-10-11
**Status:** INCOMPLETE — one seed fully evolved, controls partial, held-out evaluation not run
**Integrity:** every number below is read from an artifact on disk; nothing is estimated,
rounded up, or inferred. No result in this file was altered to support a claim.

This document reports the outcome of the pre-registered case study described in
[`PROJECT_PLAN.md`](PROJECT_PLAN.md) §4, plus the baseline pilot that preceded it. It is
the authoritative source for these runs; the report and presentation quote it verbatim.

---

## 1. What was executed

| Run | Date | Status | Provider calls |
|---|---|---|---|
| Pilot baseline (`results/pilot/`) | 2026-10-09 | **COMPLETE** | 150 |
| Case study seed 42, evolve arm | 2026-10-10/11 | **COMPLETE** (8 generations) | 416 |
| Case study seed 42, random control | 2026-10-11 | **INCOMPLETE** (38/48 genomes) | 319 |
| Case study seed 43, evolve arm | 2026-10-11 | **INCOMPLETE** (partial, restarted once) | 280 |
| Case study seed 44, evolve arm | 2026-10-11 | **INCOMPLETE** (partial, restarted once) | 165 |
| Case study seeds 43/44, random controls | — | **NOT STARTED** | 0 |
| Held-out IFEval-141 evaluation, GSM8K-150 confirmation, llama3.2 transfer | — | **NOT RUN** | 0 |
| **Total new provider calls (Day 0–1 work)** | | | **1,330** |

All runs used `qwen2.5:1.5b` on local Ollama (`:11434`), ThreadPool `max_workers=2`,
`OLLAMA_NUM_PARALLEL=2`, 45 s timeout, 128 output tokens, cache ON per arm. Runs were
stopped on 2026-10-11 when the project was switched to ship-without-further-compute.

The 24 md5-pinned protected artifacts and all historical E0–E16 result files are
byte-identical (unchanged by this work).

---

## 2. Pilot baseline (complete) — `results/pilot/pilot_report.json`

50 IFEval-train tasks + 25 GSM8K tasks, one generation-0 agent each, 0 execution failures.

| Benchmark | Prompt | Mean instruction score | Strict (all instructions) |
|---|---|---|---|
| IFEval (n=50) | **naive** | **0.45** | **0.36** |
| IFEval (n=50) | CoT | 0.24 | 0.14 |
| GSM8K (n=25) | **naive** | **0.12** | **0.12** |
| GSM8K (n=25) | CoT | 0.04 | 0.04 |

**Finding:** on this sub-3B model the naive prompt (direct, concise, no verification)
beats the chain-of-thought prompt by a wide margin on both benchmarks. Throughput: 4.4
calls/min. This matches the earlier E0–E15 era result that strategy-heavy prompts do not
help small models.

---

## 3. Evolution run, seed 42 (complete) — `results/case_study/seed_42/evolved/result.json`

Pre-registered protocol: population 6 (2 hand-designed seeds: naive + CoT, 4 generated),
8 generations, elite 1, tournament 3, mutation rate 0.2, fitness = mean instruction score
on a seed-keyed minibatch of 12 IFEval-train tasks, early-stop if best fitness flat
across 2 generations.

Best fitness per generation (from `result.json`, `stopped_early: null`):

| Gen | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 |
|---|---|---|---|---|---|---|---|---|
| Best | 0.542 | 0.486 | 0.389 | 0.417 | 0.292 | 0.472 | 0.458 | 0.528 |
| Mean | 0.375 | 0.465 | 0.252 | 0.347 | 0.215 | 0.417 | 0.417 | 0.486 |

The generation-0 best (0.542) was the naive seed itself (`temperature 0.0`). The final
generation-7 best was 0.528 — **evolution never exceeded its starting naive seed on the
training minibatch**, though the population mean improved from 0.375 → 0.486. The
pre-registered primary claim (evolved > naive on held-out IFEval strict) was therefore
**not tested to a conclusion**: no held-out evaluation was run, because the search itself
did not produce a winner to evaluate.

---

## 4. Why evolution could not improve — diagnosed root causes

Post-hoc diagnosis from source inspection and artifact analysis (no provider calls,
performed 2026-10-11 after runs were stopped):

1. **The search space did not match the pre-registered protocol.** The protocol lists
   `system_prompt` and `model` as searchable genes, but `GenomeMutator`
   (`src/evoagent/evolution/mutation.py`) only toggles the three strategy enums and
   temperature — approximately 54 reachable configurations. After generation 0 no new
   system prompt can enter the population (the factory hardcodes one default), so the
   single largest lever found by the pilot (prompt wording) was frozen. This is a
   **conformance defect, acknowledged before any held-out test data was touched**;
   the fix (a default-off prompt pool) was written up but not shipped, and all runs
   under the defective search space are reported as-is.

2. **The 128-token output cap truncates length-constrained tasks.** 128 tokens ≈ 90
   words; the IFEval-train split contains 40 constraints requiring ≥100 words and 31
   requiring ≥200 words. Those tasks are unsatisfiable within the cap for every arm
   equally, compressing the achievable ceiling.

3. **Minibatch noise.** Fitness is measured on 12 resampled tasks per generation; the
   ±0.1 swings between generations (e.g. gen 4 → 5) are consistent with sampling noise
   at n=12. This was pre-registered and kept; the design assumed a final held-out
   evaluation to arbitrate, which was never reached.

Together these three effects explain the observed flat trajectory: the search could only
tune three strategy switches and a temperature on a model where the pilot showed those
switches *hurt*, while a fixed prompt and truncated outputs capped the ceiling.

---

## 5. Random control (incomplete)

Seed 42 random search evaluated 38 of the budget-matched 48 genomes before being
stopped (state in `results/case_study/seed_42/random/state.json`). Seeds 43/44 controls
were never started. **No evolved-vs-random comparison is possible.**

---

## 6. Claims status against the pre-registered table

| Tier | Claim | Status |
|---|---|---|
| **Primary** | Evolved > naive on held-out IFEval strict, 3 seeds, CI > 0 | **NOT TESTED** — 1 of 3 evolve arms complete; held-out set never evaluated |
| Secondary | Evolved vs. hand-crafted prompt | **NOT TESTED** |
| Secondary | Evolved vs. budget-matched random search | **NOT TESTED** — controls partial |
| Exploratory | Transfer to `llama3.2:3b` | **NOT TESTED** |

**No claim is made either way.** This file reports a null/incomplete outcome honestly;
it does not substitute a different claim, a different metric, or a different split.

---

## 7. What a completed run would require (future work, not done)

1. Apply the `prompt_pool` conformance fix so mutation can edit `system_prompt`
   (default-off; 1081-test suite must stay green).
2. Re-run all six arms (3 evolve + 3 controls) to the pre-registered budgets (~2,600
   fresh calls ≈ 10 h serial-equivalent on this hardware).
3. Evaluate winners and baselines on the untouched held-out IFEval-141 split
   (`benchmarks/ifeval_test.yaml`), GSM8K-150, and the `llama3.2` transfer arm; report
   paired bootstrap CIs from `src/evoagent/experiments/stats.py`.

The benchmark data, scorers, statistics module, drivers, and tests for all of the above
already exist and are covered by the suite.

---

## 8. Reproducing what exists

```bash
# pilot (requires local Ollama; ~15 min for the cached-report regeneration path)
python scripts/run_pilot.py

# case-study driver (authorization-gated; CASE_STUDY_CONFIRMATION must be provided)
python scripts/run_case_study.py evolve --seed 42
python scripts/run_case_study.py control --seed 42

# offline: every number in this file, read from artifacts
python - <<'EOF'
import json
r = json.load(open("results/case_study/seed_42/evolved/result.json"))
print([round(g["best_fitness"], 3) for g in r["generations"]])
EOF
```

The test suite (1081 passed, 4 pre-existing warnings) covers the scorers, early-stop,
minibatch seeding, thread-safety, stats module, both drivers, and the offline CLI:

```bash
pytest -q --ignore=tests/repo/test_evaluation.py
```
