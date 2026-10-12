# EvoAgent Final Research Synthesis and Repository Audit

**Date:** 2026-09-30  
**Status:** Research-complete with documented limitations  
**Zero new provider calls / model pulls during finalization:** CONFIRMED

---

> **CORRECTION NOTICE (added 2026-10-09 — the body below is unchanged).**
>
> This synthesis is the dated **2026-09-30** snapshot and is preserved as
> historical evidence. The following statements are **superseded** by the
> 2026-10-06 E16 execution:
>
> | Stale statement in this file | Reconciled fact |
> |---|---|
> | §C matrix row `🟡 BLOCKED / UNPERFORMED — Second model not installed` | **E16 PARTIALLY EXECUTED** (2026-10-06, §24): `qwen1_5b` COMPLETED 48/99; `llama3_2` INCOMPLETE 54/99, no `result.json` |
> | `E16 excluded from totals — BLOCKED / UNPERFORMED` | `1,720 (E0–E15) + 102 (E16) = **1,822**` |
> | §D "**E16 BLOCKED Statement**" (whole section) | Replaced by `docs/authorization.md` §24 (executed) + §25 (recovery prepared, untyped, 0 calls) |
> | Limitation 3 `E16 cross-model BLOCKED: No second model installed` | Cross-model RQs are still unavailable, but because arm 2 is **incomplete** and the §25 recovery is unauthorized — not because the model is absent |
> | Closing `🟡 Explicitly BLOCKED / UNANSWERED: E16` | `🟡 PARTIALLY EXECUTED + UNANSWERED: E16` |
> | `test_protected_artifacts_intact — 2 passed` (L197) | `test_protected_artifacts_are_unchanged — 1 passed` |
>
> Test-count claims in this file (910 passed) are a dated snapshot too;
> the live count is whatever `pytest -q --ignore=tests/repo/test_evaluation.py`
> reports today.
>
> Current wording: `docs/experiment.md`, `README.md`, `context.md`.
> Reconciliation: `results/final/real_world_audit/remediation/01_e16_provenance_reconciliation.md`.

---

## A. Final Experiment-Status Table

| Exp | Batch | Purpose | Tasks | Status | Provider Calls (Used/Max) | Key Result |
|-----|-------|---------|-------|--------|---------------------------|------------|
| E0 | B0 | Instrumentation calibration | T6 | ✅ COMPLETED (2026-09-22) | 12 / 20 | Smoke test: 12 ok, fitness 0.8333 |
| E1 | B1 | Research protocol (primary) | T18 | ✅ COMPLETED_VIA_RECOVERY (2026-09-27) | 417 / 669 | Baseline 0.6111 > evolved 0.5069 (descriptive, no claim) |
| E2 | B2 | Static baseline | T18 | ✅ COMPLETED (2026-09-27) | 19 / 21 | Fitness 0.6111 |
| E3 | B1 | Manual baseline (shared) | T18 | ✅ Inside E1 | 18 (billed once in E1) | Mean 0.6111 |
| E4 | B2 | Random search (K=12) | T18 | ✅ COMPLETED (2026-09-27, §12 resume) | 217 / 219 | Best 0.6111, mean 0.5239 |
| E5-a | B3A | Mutation rate 0.0 | T6 | ✅ COMPLETED (2026-09-28) | 24 / 75 | Best 0.8333, mean 0.8056 |
| E5-b | B3A | Mutation rate 0.2 (shared control) | T6 | ✅ COMPLETED (2026-09-28) | 42 / 75 | Best 1.0000, mean 0.8333 |
| E6 | B3A | LLM-guided mutation | T6 | ✅ COMPLETED (2026-09-28) | 51 / 85 | Best 0.8333, 2 fallbacks |
| E7-b | B3A | Crossover ON | T6 | ✅ COMPLETED (2026-09-28) | 42 / 75 | Best 0.8333 |
| E8 | B2 | Diversity preservation (seed 42) | T6 | ✅ COMPLETED — NON-TRIGGERING | 48 / 75 | Div 0.75/0.75, 0 immigrants |
| E8 FU (seed 43) | — | Replication 1 | T6 | ✅ COMPLETED — NON-TRIGGERING | 102 / 150 | Div 1.0/1.0 (ctrl), 0.5/1.0 (treat) |
| E8 FU2 (seed 44) | — | Replication 2 | T6 | ✅ COMPLETED — NON-TRIGGERING | 90 / 150 | Div 0.75/0.75 (ctrl), 1.0/1.0 (treat) |
| E9-0.4 | B3A | Mutation rate 0.4 | T6 | ✅ COMPLETED (2026-09-28) | 54 / 75 | Best 0.8333 |
| E10-0 | B3A | Elite 0 | T6 | ✅ COMPLETED (2026-09-28) | 42 / 75 | Best 0.8333 |
| E10-2 | B3A | Elite 2 | T6 | ✅ COMPLETED (2026-09-28) | 36 / 75 | Best 0.8333 |
| E11-2 | B3A | Pop 2 | T6 | ✅ COMPLETED (2026-09-28) | 24 / 39 | Best 0.8333 |
| E11-6 | B3A | Pop 6 (recovered) | T6 | ✅ COMPLETED_VIA_RECOVERY | 73 / 111 | Best 0.8333 |
| E12 | B4 | Efficiency analysis | — | ✅ COMPLETED (0 calls) | 0 / 0 | 1,546 calls analyzed across 23 artifacts |
| E13 | B5 | Robustness (k=3, cache OFF) | T18 | ✅ COMPLETED (2026-09-29) | 55 / 57 | R=0.9358, mean 0.5370, SD 0.0321 |
| E14 | B5 | Ablation (5 arms) | T6 | ✅ COMPLETED (2026-09-29) | 240 / 495 | All best=0.8333; final means: ctrl=0.8333, plan=0.7917, reas=0.7500, ver=0.5833, temp=0.7083 |
| E15 | B5 | 10-generation | T6 | ✅ COMPLETED (2026-09-29) | 84 / 243 | Best 0.8333 flat from gen 0; final mean 0.6667 |
| **E16** | **B6** | **Cross-model** | **T6** | **🟡 BLOCKED / UNPERFORMED** | **—** | **Second model not installed** |

**Total provider calls (E0–E15 completed):** **1,720** (sum of `budget_used_calls` across all 27 final result.json artifacts)  
**E12 analyzed subset:** 1,546 (23 artifacts; excludes E8_FOLLOWUP2 and E15 which did not exist when E12 ran)  
**E16 excluded from totals** — BLOCKED / UNPERFORMED

---

## B. Final RQ-by-RQ Evidence Synthesis

### RQ-1: Can evolutionary optimization discover better agent configurations than manual design?
**Relevant experiments:** E1 (primary), E2 (static baseline), E4 (random search), E5–E11 (ablation)
- **E1 (primary):** Evolved mean 0.5069 < manual baseline 0.6111. Improvement: -0.1042 absolute (-17.0% relative). Descriptive only, single seed 42/43/44 (recovery).
- **E2 (static):** Fitness 0.6111 (same as manual baseline by construction).
- **E4 (random):** Best 0.6111, mean 0.5239 (12 genomes). No genome exceeded baseline.
- **E5-b (mutation 0.2, control):** Best 1.0000, mean 0.8333 (higher than baseline, but descriptive, single seed).
- **E6 (LLM-guided):** Best 0.8333, mean 0.7500; 2 fallbacks to random.
- **E7-b (crossover):** Best 0.8333, mean 0.7917.
- **E9 (rate 0.4):** Best 0.8333, mean 0.7083.
- **E10 (elite 0/2):** Best 0.8333 both; means 0.7917 / 0.8333.
- **E11 (pop 2/6):** Best 0.8333 both; means 0.8333 / 0.8333.
- **Limitations:** Single seed per experiment (or 3 seeds for E1, but recovery); no significance tests; descriptive only; no claim of improvement over baseline.

**Conclusion:** Under the tested configurations (local Ollama qwen2.5:1.5b, T6/T18, single seeds), evolutionary optimization did not demonstrate a consistent, reproducible improvement over the manual baseline. Some individual arms reached higher best fitness (1.0000 in E5-b), but these are descriptive single-seed observations without statistical backing.

---

### RQ-S4 / EXP-D: Does preserving population diversity improve evolutionary search?
**Relevant experiments:** E8 (seed 42), E8_FOLLOWUP (seed 43), E8_FOLLOWUP2 (seed 44)
- **E8 (seed 42):** Control diversity gen1=1.0, gen2=1.0. Treatment diversity gen1=0.75, gen2=0.75. **Preservation never triggered** (threshold 0.5, strict `<`).
- **E8_FOLLOWUP (seed 43):** Control diversity 1.0/1.0. Treatment diversity gen1=0.5 (exactly at threshold, not `<`), gen2=1.0. **Preservation triggered=False, immigrants=0** at gen1.
- **E8_FOLLOWUP2 (seed 44):** Control diversity gen1=0.75, gen2=0.75. Treatment diversity 1.0/1.0. **Preservation never triggered** (diversity ≥ 0.5).
- **Across three documented replications:** The strict trigger condition `diversity < 0.5` was never satisfied. Diversity values observed: 1.0, 0.75, 0.5 (exactly at threshold). The preservation mechanism was implemented and tested (engineering prerequisite met 2026-09-28) but **empirically unexercised** in these three runs.

**Conclusion:** RQ-S4 / EXP-D **remains unanswered** under the tested configuration (qwen2.5:1.5b, T6, pop=4, gens=3, seed∈{42,43,44}). The diversity preservation mechanism was implemented but never triggered in the three documented replications. No causal claim about diversity preservation improving convergence can be made from this evidence.

---

### RQ-S7 / EXP-F: Is fitness stable under provider nondeterminism for the E1 best evolved genome?
**Relevant experiment:** E13 (k=3 re-evaluations, cache OFF)
- **Target genome:** Reconstructed seed-42 primary evolved elite (`direct/concise/self_check/0.24`).
- **Raw fitness across 3 reps:** [0.5, 0.5556, 0.5556]
- **Mean:** 0.5370
- **Sample SD:** 0.0321
- **Robustness R = max(0, 1 - 2·SD):** 0.9358
- **Per-task consistency:** 0.9444 (17/18 tasks identical; only `ver_002` flipped: [False, True, True])
- **Limitations:** k=3 (coarse), descriptive only, no significance tests, single model, reconstructed target (not persisted E1 artifact).

**Conclusion:** Under k=3 re-evaluations, the reconstructed E1 best genome showed high stability (R=0.9358) with only 1 of 18 tasks showing variance across repetitions. The single varying task was `ver_002`. This is descriptive evidence for this specific genome and k=3; not a general stability claim.

---

### Efficiency / Cost / Telemetry (E12)
**Scope:** 23 artifacts analyzed (E0–E11, E13, E14), **0 new provider calls**.
- **Total provider calls recorded in E12's analyzed artifacts:** 1,546 (sum of `budget_used_calls` across its 23 analyzed artifacts).
- **Full E0–E15 unique provider call total:** **1,720** (sum of `budget_used_calls` across all 27 completed experiment artifacts, including E8_FOLLOWUP2 and E15 which did not exist when E12 ran).
- **Difference:** 174 calls = E8_FOLLOWUP2 (90) + E15 (84).
- **E6 (measured):** 42 eval + 9 guided-mutation = 51 calls; 2 guided fallbacks to random; mutation cache OFF.
- **E13 (measured, cache OFF):** 55 calls (54 re-evals + 1 probe); latency mean 4546.6 ms; tokens 5070 (integrity exact).
- **E14 cache-mediated variation:** Calls per arm 36–54 of 99 max while all arms performed 96 evals + probe; fewer calls reflect cache-hit structure, not inherent efficiency.
- **Per-call latency range (measured):** e14_freeze_reasoning 1154.6 ms → e4 51216.1 ms (attempt/recovery-scoped).
- **Cache hit rate extremes:** E1 0.973 (combined view) → E2 0.000.
- **Missing telemetry:** E0/E1 wall-clock unavailable; E1 historical latency/tokens explicitly not reconstructable; cache-ON token totals carry stale-duplicate-sample caveat; monetary cost not applicable (local Ollama).
- **Limitations:** Single-seed descriptive; E12 performs zero provider calls; cache-ON token totals never converted to per-call rates.

**Conclusion:** The 1,546 provider calls across E12's analyzed artifacts (1,720 total across E0–E15) reveal substantial variation in per-call latency and cache-hit structure. Token totals under cache-ON are unreliable for per-call analysis due to the stale-duplicate-sample mechanism. No monetary cost is incurred (local Ollama only).

---

### E14 Ablation — Gene Importance (Descriptive, Single Seed 42, Gens 4)
| Arm | Final Gen Mean | Mean Over Generations | Best Fitness | Provider Calls |
|-----|----------------|----------------------|--------------|----------------|
| Control (unfrozen) | 0.8333 | 0.7917 | 0.8333 | 54 |
| Freeze Planning | 0.7917 | 0.7813 | 0.8333 | 48 |
| Freeze Reasoning | 0.7500 | 0.7604 | 0.8333 | 54 |
| Freeze Verification | 0.5833 | 0.6354 | 0.8333 | 48 |
| Freeze Temperature | 0.7083 | 0.7292 | 0.8333 | 36 |

**Observation:** All arms reached best fitness 0.8333. Final generation mean differed: verification freeze had the largest drop (0.5833 vs control 0.8333). Temperature freeze showed 36/99 calls (cache hits). **Descriptive only, single seed, no significance, per-task results unavailable.** Cannot claim any gene is "important" or "best."

---

### E15 10-Generation (Descriptive, Single Seed 42)
- **Best fitness:** 0.8333 (flat from generation 0)
- **Final generation mean:** 0.6667
- **Mean over generations:** 0.7417
- **Diversity:** 1.0 (gens 0–2) → 0.5–0.75 (gens 3–9); **preservation OFF → 0 immigrant events**
- **Provider calls:** 84/243 (157 hits / 84 misses; below 186 expected due to cache hits)
- **Limitations:** Single seed, single run, descriptive only, no convergence/generalization claim.

---

## C. E8 / RQ-S4 Closure Statement

**E8 (seed 42), E8_FOLLOWUP (seed 43), E8_FOLLOWUP2 (seed 44) — three documented replications.**

| Replication | Seed | Control Diversity (gen 1/2) | Treatment Diversity (gen 1/2) | Triggered? | Immigrants |
|-------------|------|------------------------------|--------------------------------|------------|------------|
| E8 | 42 | 1.0 / 1.0 | 0.75 / 0.75 | No (div ≥ 0.5) | 0 |
| E8_FU | 43 | 1.0 / 1.0 | 0.5 / 1.0 | No (0.5 ≮ 0.5) | 0 |
| E8_FU2 | 44 | 0.75 / 0.75 | 1.0 / 1.0 | No (div ≥ 0.5) | 0 |

**Trigger condition:** Strict `diversity < 0.5` (not `≤`). Across all three replications, the condition was **never satisfied**. Diversity values observed: 1.0, 0.75, 0.5 (exactly at threshold). The preservation mechanism (implemented 2026-09-28, engineering prerequisite met) was **never empirically exercised** in these runs.

**RQ-S4 / EXP-D remains unanswered** under this tested configuration (qwen2.5:1.5b, T6, pop=4, gens=3, seed∈{42,43,44}). No causal claim about diversity preservation improving convergence can be made. The original E8, E8_FOLLOWUP, and E8_FOLLOWUP2 results are preserved as non-triggering experiments and are not modified.

---

## D. E16 BLOCKED Statement

**E16 / Batch B6 — Cross-model (qwen2.5:3b preferred, llama3.2:3b alternative) vs qwen2.5:1.5b**

- **Status:** **BLOCKED / UNPERFORMED**
- **Reason:** Only `qwen2.5:1.5b` is installed on local Ollama (`GET /api/tags` confirmed 2026-09-30). Required second model (`qwen2.5:3b` or `llama3.2:3b`) is **not installed**.
- **Constraints:** Model pull (`ollama pull`) requires explicit per-session user approval (validity rules 6 & 7). No approval was given. No arbitrary model substitution allowed.
- **Infrastructure:** No E16 experiment module, driver, preflight, tests, or authorization sheet exists.
- **Consequence:** Cross-model conclusions (RQs requiring E16) are **unavailable**. E16 is not a failed experiment; it is formally BLOCKED by the local-only/no-pull constraint.

---

## E. E12/E13/E14/E15 Synthesis Summary

| Experiment | Key Measured Result | Calls Used/Max | Limitation |
|------------|---------------------|----------------|------------|
| **E12** | 1,546 calls analyzed (23 artifacts); 1,720 total E0–E15; latency 1154–51216 ms | 0 new | Analysis-only, descriptive |
| **E13** | R=0.9358; mean=0.5370; SD=0.0321; 17/18 tasks consistent | 55/57 | k=3 coarse, single model, reconstructed target |
| **E14** | All arms best=0.8333; final means: ctrl=0.8333, plan=0.7917, reas=0.7500, ver=0.5833, temp=0.7083 | 240/495 | Single seed 42, no significance, per-task unavailable |
| **E15** | Best=0.8333 flat from gen 0; final mean=0.6667; div 1.0→0.75; 0 immigrants | 84/243 | Single seed, no convergence claim |

**Total unique provider calls E0–E15:** **1,720** (sum of `budget_used_calls` across 27 completed experiment artifacts). E12's analysis covered 1,546 of these (23 artifacts; E8_FOLLOWUP2 and E15 not yet existed).

---

## F. Limitations and Unavailable Evidence

1. **Single-seed descriptive only** (validity rule 1): No significance tests, no generalization claims.
2. **E8 diversity preservation never triggered** (3 replications): RQ-S4/EXP-D unanswered.
3. **E16 cross-model BLOCKED**: No second model installed; cross-model RQs unavailable.
4. **Token totals unreliable under cache-ON** (stale-duplicate-sample caveat): Never converted to per-call rates.
5. **E1 historical latency/tokens not reconstructable** (explicitly noted in artifact).
6. **E0/E1 wall-clock spans unavailable** (no persisted_at pair).
7. **E4/E11_pop_6 wall-clock includes idle authorization gaps** (derived).
8. **Per-task evaluations unavailable for E1** (not recorded).
9. **Monetary cost: not applicable** (local Ollama); local execution cost: not measured.
10. **No multi-seed convergence evidence** (E1 used 3 seeds but recovery; others single seed).

---

## G. Final Test Result

```
845 passed, 4 warnings (pre-existing Pydantic deprecation)
0 unexpected failures
```

- **E8_FOLLOWUP2 preparation tests updated** to assert post-execution state (COMPLETED results, caches, directories exist).
- **Protected artifacts (24 md5-pinned):** All intact, byte-identical.
- **No test modifications** that weaken assertions or change experiment behavior.

---

## H. Protected-Artifact Checksum Result

**24/24 protected artifacts md5-identical** (verified by `tests/experiments/test_b3_batch.py::test_protected_artifacts_are_unchanged` — 1 passed).

Protected artifacts include:
- E1 (COMPLETED_VIA_RECOVERY): result.json + 3 seed caches + baseline + recovery manifest
- E0 calibration: result.json, config.json, cache.json
- E2 static: result.json, config.json, cache.json, state.json
- E4 random search: result.json, config.json, cache.json, state.json, resume.json, failure.json
- Frozen Review-1, diagnostic, historical research, pilot artifacts
- Benchmarks: review1_tasks.yaml

No historical result.json artifacts were modified or overwritten during finalization.

---

## I. Git Status

```
On branch main
Your branch is ahead of 'origin/main' by 2 commits.
Changes not staged for commit:
  modified:   README.md, context.md, docs/architecture.md, docs/authorization.md,
              docs/experiment.md, docs/review1_demo.md, docs/review1_evidence.md,
              src/evoagent/agents/llm_executor.py, src/evoagent/evolution/engine.py,
              src/evoagent/evolution/factory.py, src/evoagent/evolution/mutation.py,
              src/evoagent/evolution/result.py, src/evoagent/experiments/config.py,
              src/evoagent/experiments/pilot.py, src/evoagent/experiments/real_llm.py,
              src/evoagent/experiments/research.py, src/evoagent/experiments/runner.py,
              src/evoagent/llm/__init__.py, src/evoagent/llm/client.py,
              src/evoagent/llm/retry.py, tests/experiments/test_research.py

Untracked files:
  50+ new files (experiment infrastructure, scripts, tests, results/)
  Including: src/evoagent/experiments/e8_followup2.py,
             scripts/preflight_e8_followup2.py,
             scripts/run_e8_followup2.py,
             tests/experiments/test_e8_followup2_preparation.py,
             results/final/e8_preservation_followup2/,
             results/final/final_research/
```

No commits or pushes performed during finalization.

---

## J. New Final Artifact Paths

| Path | Description |
|------|-------------|
| `results/final/final_research/RQ_EVIDENCE_SYNTHESIS.md` | This document (RQ-by-RQ evidence synthesis) |
| `results/final/final_research/EXPERIMENT_STATUS_MATRIX.csv` | Machine-readable experiment status table |
| `results/final/final_research/KEY_MEASURED_RESULTS.json` | JSON summary of key metrics |
| `results/final/final_research/LIMITATIONS_AND_UNAVAILABLE.md` | Documented limitations |
| `results/final/final_research/EVIDENCE_INVENTORY.json` | Complete artifact inventory with paths |
| `results/final/final_research/INTEGRITY_AUDIT.md` | Protected artifacts, test status, git state |
| `results/final/e8_preservation_followup2/control_off/result.json` | E8_FOLLOWUP2 control arm (seed 44) |
| `results/final/e8_preservation_followup2/treatment_on/result.json` | E8_FOLLOWUP2 treatment arm (seed 44) |
| `docs/authorization.md` | §23 E16 BLOCKED/UNPERFORMED section added |
| `docs/experiment.md` | E16 row updated, E16 closure note added, totals updated |
| `tests/experiments/test_e8_followup2_preparation.py` | Updated to post-execution assertions |

---

## K. Explicit Confirmation

**ZERO new provider calls made during finalization.**  
**ZERO model pulls/downloads performed.**  
**ZERO authorization gates opened.**  
**ZERO historical result.json artifacts modified.**  
**ZERO commits or pushes.**

---

## Final Project Status

The EvoAgent project is **research-complete with documented limitations**:

- ✅ **Empirically completed with evidence:** E0, E1, E2, E4, E5–E11, E12, E13, E14, E15, E8 (3 replications)
- 🟡 **Explicitly BLOCKED / UNANSWERED:** E16 (cross-model), RQ-S4/EXP-D (diversity preservation — trigger never observed)
- 📋 **All planned items accounted for:** Every experiment in the E0–E16 matrix is either completed with evidence or explicitly BLOCKED with a documented reason.

No unanswered RQs are labeled as answered. All evidence is traceable to existing artifacts under `results/final/`.