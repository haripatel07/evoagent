# Limitations and Unavailable Evidence

**Generated:** 2026-09-30  
**Project:** EvoAgent Final Research Synthesis

---

> **CORRECTION NOTICE (added 2026-10-09 — the body below is unchanged).**
>
> This file is the dated **2026-09-30** snapshot and is preserved as
> historical evidence. Two classes of statement in it were superseded by
> events that had not happened when it was generated:
>
> 1. **§1.7** "E16 BLOCKED → all cross-model RQs unavailable" and **§4.1**
>    "E16 BLOCKED — second model not installed" are **stale**. The second
>    model (`llama3.2:latest`, 2.02 GB) was installed with explicit user
>    approval on 2026-10-06, and `docs/authorization.md` **§24** was
>    authorized in-session and **SPENT** the same day: arm `qwen1_5b`
>    **COMPLETED** (48/99 calls, best 0.8333, mean 0.7604) and arm
>    `llama3_2` **INCOMPLETE** (54/99 calls, 51 ok / 3 non-retryable
>    `TimeoutError`, 4/4 generations, no `result.json`).
> 2. **The conclusion survives.** Cross-model RQs remain **unavailable**,
>    because the §25 recovery sheet is PREPARED / NOT AUTHORIZED / NOT
>    EXECUTED (0 calls) and validity rule 7 requires an *executed and
>    completed* E16 with two finished arms.
>
> Current wording: `docs/experiment.md`, `README.md`. Reconciliation:
> `results/final/real_world_audit/remediation/01_e16_provenance_reconciliation.md`.

---

## 1. Experimental Design Limitations

### 1.1 Single-Seed Descriptive Only (Validity Rule 1)
- **Rule:** "Single seed ⇒ descriptive claims only; no significance tests."
- **Impact:** All experiments (except E1 with 3 seeds, but recovery) use single seed 42. No statistical significance tests performed. No generalization claims possible.
- **Experiments affected:** E0, E2, E3, E4, E5–E11, E13, E14, E15, E8 (all three replications are separate single-seed runs, not a multi-seed study).

### 1.2 Task Set Mixing Forbidden (Validity Rule 2)
- **Rule:** "Never mix T6 and T18 within a comparison."
- **Impact:** E1/E2/E3/E4 use T18; E0, E5–E11, E13, E14, E15, E8 use T6. Cross-task-set comparisons invalid.
- **E13** uses T18 but targets a T6-derived genome (reconstructed from E1 T18 run) — documented limitation.

### 1.3 No Cache Sharing (Validity Rule 3)
- **Rule:** "Never share cache files across compared arms or seeds."
- **Enforced:** Every arm has isolated cache file. E1 used per-seed caches + shared baseline cache. E14 each arm has own cache.

### 1.4 Negative Results Preserved (Validity Rule 4)
- **Rule:** "Negative and 0.0 results stay in the record — never discarded."
- **Enforced:** E1 shows evolved < baseline; E4 mean < baseline; E8 preservation never triggered. All recorded.

### 1.5 Fresh Authorization Per Batch (Validity Rule 5)
- **Rule:** "Each batch needs fresh per-session authorization; old approvals do not carry forward."
- **Enforced:** B0, B1, B2, B3A, B5 each had separate in-session confirmations. Gates reset after execution.

### 1.6 Local Ollama Only (Validity Rule 6)
- **Rule:** "Local Ollama only; no cloud/paid fallback."
- **Enforced:** All sheets forbid cloud/paid fallback. Loopback guard active. No cloud calls made.

### 1.7 Cross-Model Requires E16 (Validity Rule 7)
- **Rule:** "Cross-model claims require E16 after the second model is installed and authorized."
- **Impact:** E16 BLOCKED → all cross-model RQs unavailable.

---

## 2. Specific Experiment Limitations

### 2.1 E8 / RQ-S4 / EXP-D — Diversity Preservation Never Triggered
- **Three replications executed** (seeds 42, 43, 44)
- **Trigger condition:** `diversity < 0.5` (strict less-than)
- **Observed diversity values:** 1.0, 0.75, 0.5 (exactly at threshold)
- **Result:** Preservation mechanism **never exercised** in three documented replications
- **RQ-S4 / EXP-D remains unanswered** under tested configuration
- **Cannot claim** diversity preservation improves convergence

### 2.2 E13 — Robustness k=3 Limitation
- **k=3** (planned minimum) is coarse for SD estimation
- **Descriptive only** — no significance tests
- **Single model** (qwen2.5:1.5b)
- **Reconstructed target** (not persisted E1 genome artifact)
- **Single genome** tested (seed-42 primary evolved elite)

### 2.3 E14 — Ablation Single Seed, No Per-Task Results
- **Single seed 42** — descriptive only
- **No significance tests**
- **Per-task results unavailable** (`record_evaluations=false`)
- **All arms best=0.8333** — differences only in means
- **Cannot claim** any gene is "important" or "best"

### 2.4 E15 — 10-Generation Single Run
- **Single seed 42, single run** — descriptive only
- **No convergence/generalization claim**
- **Best fitness flat at 0.8333 from generation 0**
- **Diversity 1.0 → 0.75** with preservation OFF → 0 immigrants
- **84 calls ≪ 186 expected** due to cache hits

### 2.5 E1 — Recovery with Conservative Accounting
- **Original attempt AUTHORIZED_RUN_FAILED** (1 HTTP 500)
- **Recovery pre-charged conservative budget** (399 of 669)
- **Historical latency/tokens explicitly not reconstructable** (artifact accounting_note)
- **Retries UNKNOWN** (in-process counter lost)
- **18 new calls only** (baseline evaluations)

### 2.6 E4 — Two-Attempt Efficiency
- **Attempt 1:** 216 calls, 1 non-retryable timeout (failed validation)
- **Attempt 2 (resume):** 1 new call, 215 from cache
- **Combined:** 217/219 calls; wall-clock includes ~1519s idle gap
- **Latency/token scopes documented separately** (attempt_1 vs attempt_2)

---

## 3. Telemetry and Measurement Limitations

### 3.1 Token Totals Under Cache-ON Unreliable
- **Mechanism:** Stale-duplicate-sample in CachingLLMClient (verified in source)
- **Effect:** Cache hits may return stale token counts from different prompt
- **Policy:** "Token totals carry the E12 stale-duplicate-sample caveat and are never converted into per-call rates"
- **E12 finding:** Token integrity caveat applies to 20 experiments

### 3.2 E1 Historical Latency/Tokens Not Reconstructable
- **Explicit in artifact:** "historical aggregates not reconstructable"
- **Recovery run:** Only 18-call recovery latency/tokens available
- **Historical 396 cached calls:** No per-call latency or tokens

### 3.3 E0/E1 Wall-Clock Spans Unavailable
- **No persisted_at pair** recorded for these experiments
- **Cannot compute** total wall-clock duration

### 3.4 E4/E11_pop_6 Wall-Clock Includes Idle Gaps
- **E4:** ~1519s idle authorization gap between attempts
- **E11_pop_6:** Recovery gap included in derived span
- **Derived, not measured** wall-clock

### 3.5 Per-Task Evaluations Unavailable for E1
- **`record_evaluations=false`** for E1
- **Cannot do per-category analysis** for primary experiment

### 3.6 Monetary Cost Not Applicable
- **Local Ollama only** — no cloud API costs
- **Local execution cost:** Not measured
- **Cost convention:** `provider_monetary_cost: not_applicable_local_ollama`

### 3.7 No Per-Call Latency Distributions
- **Only aggregates recorded:** count, mean, median, p95, max, total
- **No raw per-call data** persisted

---

## 4. Unavailable / Blocked Analyses

### 4.1 Cross-Model Generalization (E16)
- **E16 BLOCKED** — second model not installed
- **RQs requiring cross-model evidence:** Unavailable
- **No arbitrary substitution** permitted

### 4.2 Multi-Seed Convergence Evidence
- **E1 used 3 seeds** but recovery; original attempt failed
- **E8 used 3 seeds** but separate replications (not multi-seed study)
- **All other experiments:** Single seed 42 only

### 4.3 Significance Testing
- **Forbidden by validity rule 1** (single seed ⇒ descriptive only)
- **No p-values, confidence intervals, or effect sizes** reported

### 4.4 Adversarial Robustness
- **E13 measures provider nondeterminism only**
- **Not adversarial robustness** (explicitly noted in limitations)

### 4.5 Gene Importance Claims
- **E14 ablation:** All arms best=0.8333; descriptive only
- **Cannot claim** planning/reasoning/verification/temperature is "most important"
- **Per-task results unavailable** for ablation arms

---

## 5. Documentation Consistency Notes

### 5.1 E8_FOLLOWUP Artifacts vs §18 Documentation
- **E12 found discrepancy:** E8_FOLLOWUP artifacts record `granted=true` while §18/docs remain `PREPARED/UNPERFORMED`
- **Left unchanged** by E12 (flagged in inventory)
- **Actual state:** Both arms executed and COMPLETED (seed 43)

### 5.2 Experiment Matrix Labels
- **B2/B3 labels** in matrix differ from authorization.md (§11 B2 = E2+E4; §13/§14 B3/B3A = E5–E11)
- **Both labels recorded** side-by-side per instruction
- **No silent rewriting** of historical labels

### 5.3 Stale Estimates Flagged
- **E14 matrix estimate:** "+4 arms ≈ 248" marked **STALE** (recomputed 495/390)
- **E15 matrix estimate:** "~187/~243" marked **ESTIMATED** (recomputed 243/186)
- **E1–E16 totals:** Updated to exclude E16 (BLOCKED)

---

## 6. Summary

The EvoAgent research program is **complete with documented limitations**:

- ✅ **15 experiments empirically completed** (E0–E15) with evidence traceable to `results/final/`
- 🟡 **1 experiment formally BLOCKED** (E16) with documented reason
- 📋 **3 replications of E8** executed — diversity preservation never triggered
- 📋 **All RQs either answered descriptively or explicitly UNANSWERED** with documented reason
- 📋 **No unanswered RQ labeled as answered**
- 📋 **All evidence traceable** to artifacts under `results/final/`
- 📋 **Zero unsupported claims** — every measured result accompanied by its limitations

**Final status:** Research-complete with documented limitations.