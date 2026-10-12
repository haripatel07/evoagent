# Final Integrity Audit

**Generated:** 2026-09-30  
**Project:** EvoAgent  
**Phase:** Final Research Synthesis

---

## 1. Authorization Records Audit

### 1.1 Authorization Sheets in `docs/authorization.md`

| Section | Experiment | Status | Gate State | Confirmation Typed |
|---------|------------|--------|------------|-------------------|
| §9 | E0 / B0 | COMPLETED (2026-09-22) | Closed | ✅ Yes |
| §10 | E1 / B1 | COMPLETED_VIA_RECOVERY (2026-09-27) | Closed | ✅ Yes |
| §11 | E2+E4 / B2 | COMPLETED (2026-09-27) | Closed | ✅ Yes |
| §12 | E4 Resume | COMPLETED (2026-09-27) | Closed | ✅ Yes |
| §13 | B3 (E5–E11) | SUPERSEDED | Closed (False) | Never |
| §14 | B3A Group A | COMPLETED (2026-09-28) | Closed | ✅ Yes (sha256 `7cc245cc…`) |
| §15 | E11_pop_6 Recovery | COMPLETED_VIA_RECOVERY (2026-09-28) | Closed | ✅ Yes |
| §16 | Group B Reuse | FINALIZED (read-only, 2026-09-28) | N/A | N/A (0 calls) |
| §17 | E8 (seed 42) | COMPLETED (2026-09-28) | Closed | ✅ Yes |
| §18 | E8_FOLLOWUP (seed 43) | COMPLETED (2026-09-28)* | Closed (False) | ✅ Yes |
| §19 | E8_FOLLOWUP2 (seed 44) | COMPLETED (2026-09-30) | Closed | ✅ Yes |
| §20 | E13 / B5 | COMPLETED (2026-09-29) | Closed | ✅ Yes |
| §21 | E14 / B5 | COMPLETED (2026-09-29) | Closed | ✅ Yes |
| §22 | E15 / B5 | COMPLETED (2026-09-29) | Closed | ✅ Yes |
| §23 | E16 / B6 | **BLOCKED / UNPERFORMED** | Closed (False) | Never |

\* **Note on the §17, §18 and §19 headings (erratum 2026-10-06):** all three sections still read "PREPARED / NOT AUTHORIZED / NOT EXECUTED" although every batch ran — E8 (seed 42) on 2026-09-28, E8_FOLLOWUP (seed 43) on 2026-09-28 and E8_FOLLOWUP2 (seed 44) on 2026-09-30. The headings were never rewritten; the artifacts and this audit supersede them. This row previously printed "PREPARED/UNPERFORMED* / Never", which described the stale heading rather than the run and contradicted its own footnote — corrected here. E12 had flagged the same discrepancy on 2026-09-29. For all three batches the gate was opened in-session and the exact confirmation string was typed (recorded in each `result.json` `authorization` block).

### 1.2 Gate Reset Verification

> **Errata (2026-10-06).** The inventory below was recorded on 2026-09-30 and
> was **not accurate when written**. Three drivers were still open after their
> authorized executions (`RECOVERY_AUTHORIZATION_GRANTED` in E1 recovery,
> `B2_AUTHORIZATION_GRANTED` in E2, and both E4 gates), and `run_e0_calibration.py`
> and `run_e1_research.py` declared no gate at all — so five of the twelve
> lines described a state that did not exist. The E11 line names a variable
> that does not exist (the driver declares `E11_RECOVERY_AUTHORIZATION_GRANTED`),
> and the closing sentence is false as stated: the historical E2/E4
> `USER_CONFIRMATION_RECEIVED` / `USER_RESUME_CONFIRMATION_RECEIVED` receipts
> are intentionally populated evidence, not cleared strings. The gates were
> closed, the two missing gates and in-session confirmation slots were added,
> and every driver was pinned by `tests/experiments/test_driver_gates.py` on
> 2026-10-06. §1.2.1 is the re-verified state.

*As recorded 2026-09-30 (see errata above):*

All driver scripts have gates reset to `False` and confirmation strings cleared:
- `scripts/run_e0_calibration.py`: `E0_AUTHORIZATION_GRANTED = False`
- `scripts/run_e1_recovery.py`: `RECOVERY_AUTHORIZATION_GRANTED = False`
- `scripts/run_e2_static.py`: `B2_AUTHORIZATION_GRANTED = False`
- `scripts/run_e4_random_search.py`: `E4_RESUME_AUTHORIZATION_GRANTED = False`
- `scripts/run_b3_arm.py`: `B3A_AUTHORIZATION_GRANTED = False`
- `scripts/run_e11_pop6_recovery.py`: `E11_POP6_RECOVERY_AUTHORIZATION_GRANTED = False`
- `scripts/run_e8_arm.py`: `E8_AUTHORIZATION_GRANTED = False`
- `scripts/run_e8_followup.py`: `E8_FOLLOWUP_AUTHORIZATION_GRANTED = False`
- `scripts/run_e8_followup2.py`: `E8_FOLLOWUP2_AUTHORIZATION_GRANTED = False`
- `scripts/run_e13.py`: `E13_AUTHORIZATION_GRANTED = False`
- `scripts/run_e14.py`: `E14_AUTHORIZATION_GRANTED = False`
- `scripts/run_e15.py`: `E15_AUTHORIZATION_GRANTED = False`

All `*_USER_CONFIRMATION_RECEIVED = ""` (empty strings).

#### 1.2.1 Re-verified gate inventory (2026-10-06)

Every gate in `scripts/run_*.py` ships `False` and every
`*_SESSION_CONFIRMATION_RECEIVED` slot ships `""` (asserted by
`tests/experiments/test_driver_gates.py`):

| Driver | Gate(s) | Gate state | In-session slot |
|--------|---------|-----------|-----------------|
| `run_e0_calibration.py` | `E0_AUTHORIZATION_GRANTED` | `False` (gate added 2026-10-06) | `E0_USER_CONFIRMATION_RECEIVED = ""` |
| `run_e1_research.py` | `E1_FRESH_AUTHORIZATION_GRANTED` | `False` (gate added 2026-10-06) | `E1_FRESH_USER_CONFIRMATION_RECEIVED = ""` |
| `run_e1_recovery.py` | `RECOVERY_AUTHORIZATION_GRANTED` | `False` (closed 2026-10-06) | `RECOVERY_SESSION_CONFIRMATION_RECEIVED = ""` |
| `run_e2_static.py` | `B2_AUTHORIZATION_GRANTED` | `False` (closed 2026-10-06) | `E2_SESSION_CONFIRMATION_RECEIVED = ""` |
| `run_e4_random_search.py` | `B2_AUTHORIZATION_GRANTED`, `E4_RESUME_AUTHORIZATION_GRANTED` | `False` (both closed 2026-10-06) | `E4_SESSION_CONFIRMATION_RECEIVED = ""`, `E4_RESUME_SESSION_CONFIRMATION_RECEIVED = ""` |
| `run_b3_arm.py` | `B3A_AUTHORIZATION_GRANTED` | `False` | `B3A_USER_CONFIRMATION_RECEIVED = ""` |
| `run_e11_pop6_recovery.py` | `E11_RECOVERY_AUTHORIZATION_GRANTED` | `False` | `E11_RECOVERY_USER_CONFIRMATION_RECEIVED = ""` |
| `run_e8_arm.py` | `E8_AUTHORIZATION_GRANTED` | `False` | `E8_USER_CONFIRMATION_RECEIVED = ""` |
| `run_e8_followup.py` | `E8_FOLLOWUP_AUTHORIZATION_GRANTED` | `False` | `E8_FOLLOWUP_USER_CONFIRMATION_RECEIVED = ""` (cleared 2026-10-06; it had shipped as a byte-identical duplicate of `E8_FOLLOWUP_CONFIRMATION`, which its own comment and `scripts/preflight_e8_followup.py` both forbade — the executed receipt is in `result.json`) |
| `run_e8_followup2.py` | `E8_FOLLOWUP2_AUTHORIZATION_GRANTED` | `False` | `E8_FOLLOWUP2_USER_CONFIRMATION_RECEIVED = ""` |
| `run_e13.py` | `E13_AUTHORIZATION_GRANTED` | `False` | `E13_USER_CONFIRMATION_RECEIVED = ""` |
| `run_e14.py` | `E14_AUTHORIZATION_GRANTED` | `False` | `E14_USER_CONFIRMATION_RECEIVED = ""` |
| `run_e15.py` | `E15_AUTHORIZATION_GRANTED` | `False` | `E15_USER_CONFIRMATION_RECEIVED = ""` |

`scripts/run_e12.py` makes no provider calls and declares no gate.

Historical receipts are deliberately **not** cleared: `USER_CONFIRMATION_RECEIVED`
(E2) and `USER_RESUME_CONFIRMATION_RECEIVED` (E4 attempt 2) stay populated as the
executed-sheet evidence, each paired with an empty `*_SESSION_CONFIRMATION_RECEIVED`
slot that a re-run must type; every other slot, and the `authorization` block
inside each `result.json`, is the rest of that evidence. Both rules are pinned by
`tests/experiments/test_driver_gates.py`.

---

## 2. Experiment Status Verification

### 2.1 Completed Experiments (Evidence Exists)

| Experiment | Artifact Path | Status Verified | Batch |
|------------|---------------|-----------------|-------|
| E0 | `results/final/e0_calibration/result.json` | COMPLETED | B0 |
| E1 | `results/final/e1_research_fresh/result.json` | COMPLETED_VIA_RECOVERY | B1 |
| E2 | `results/final/e2_static/result.json` | COMPLETED | B2 |
| E3 | Inside E1 artifact | COMPLETED | B1 |
| E4 | `results/final/e4_random_search/result.json` | COMPLETED | B2 |
| E5-a | `results/final/e5_mutation_arms/arm_a_rate_0_0/result.json` | COMPLETED | B3A |
| E5-b | `results/final/e5_mutation_arms/arm_b_rate_0_2/result.json` | COMPLETED | B3A |
| E6 | `results/final/e6_llm_guided/result.json` | COMPLETED | B3A |
| E7-b | `results/final/e7_crossover/arm_b_crossover/result.json` | COMPLETED | B3A |
| E8 (seed 42) | `results/final/e8_preservation/control_off/result.json` + treatment | COMPLETED | E8 |
| E8_FU (seed 43) | `results/final/e8_preservation_followup/control_off/result.json` + treatment | COMPLETED | E8_FOLLOWUP |
| E8_FU2 (seed 44) | `results/final/e8_preservation_followup2/control_off/result.json` + treatment | COMPLETED | E8_FOLLOWUP2 |
| E9-0.4 | `results/final/e9_mutation_rate/rate_0_4/result.json` | COMPLETED | B3A |
| E10-0 | `results/final/e10_elitism/elite_0/result.json` | COMPLETED | B3A |
| E10-2 | `results/final/e10_elitism/elite_2/result.json` | COMPLETED | B3A |
| E11-2 | `results/final/e11_popsize/pop_2/result.json` | COMPLETED | B3A |
| E11-6 | `results/final/e11_popsize/pop_6/result.json` | COMPLETED_VIA_RECOVERY | B3A |
| E12 | `results/final/e12_efficiency/result.json` | COMPLETED | B4 |
| E13 | `results/final/e13_robustness/result.json` | COMPLETED | B5 |
| E14 (5 arms) | `results/final/e14_ablation/*/result.json` | COMPLETED | B5 |
| E15 | `results/final/e15_ten_gen/result.json` | COMPLETED | B5 |

### 2.2 BLOCKED / UNPERFORMED

| Experiment | Reason |
|------------|--------|
| E16 (Cross-model) | Second model not installed; `ollama pull` requires explicit user approval; no arbitrary substitution; no infrastructure |

### 2.3 No Other Experiments

No partial, uncompleted, or unreported experiments exist beyond those listed above.

---

## 3. Result Artifact Inventory

### 3.1 All `result.json` Artifacts (27)

1. `results/final/e0_calibration/result.json`
2. `results/final/e1_research_fresh/result.json`
3. `results/final/e2_static/result.json`
4. `results/final/e4_random_search/result.json`
5. `results/final/e5_mutation_arms/arm_a_rate_0_0/result.json`
6. `results/final/e5_mutation_arms/arm_b_rate_0_2/result.json`
7. `results/final/e6_llm_guided/result.json`
8. `results/final/e7_crossover/arm_b_crossover/result.json`
9. `results/final/e8_preservation/control_off/result.json`
10. `results/final/e8_preservation/treatment_on/result.json`
11. `results/final/e8_preservation_followup/control_off/result.json`
12. `results/final/e8_preservation_followup/treatment_on/result.json`
13. `results/final/e8_preservation_followup2/control_off/result.json`
14. `results/final/e8_preservation_followup2/treatment_on/result.json`
15. `results/final/e9_mutation_rate/rate_0_4/result.json`
16. `results/final/e10_elitism/elite_0/result.json`
17. `results/final/e10_elitism/elite_2/result.json`
18. `results/final/e11_popsize/pop_2/result.json`
19. `results/final/e11_popsize/pop_6/result.json`
20. `results/final/e12_efficiency/result.json`
21. `results/final/e13_robustness/result.json`
22. `results/final/e14_ablation/control/result.json`
23. `results/final/e14_ablation/freeze_planning/result.json`
24. `results/final/e14_ablation/freeze_reasoning/result.json`
25. `results/final/e14_ablation/freeze_verification/result.json`
26. `results/final/e14_ablation/freeze_temperature/result.json`
27. `results/final/e15_ten_gen/result.json`

### 3.2 Total Provider Calls (E0–E15): **1,720**

**Definition:** Sum of `budget_used_calls` from each of the 27 completed experiment `result.json` artifacts. Each artifact's `budget_used_calls` represents the total provider calls charged to that experiment's budget (including recovery pre-charges; budgets never reset).

**E12 analyzed subset:** 1,546 (23 artifacts analyzed by E12; excludes E8_FOLLOWUP2 and E15 which did not exist when E12 ran).

**Difference:** 174 calls = E8_FOLLOWUP2 (90) + E15 (84).

Breakdown by batch/experiment:
- B0 (E0): 12
- B1 (E1): 417 (includes 18 baseline calls; recovery pre-charged conservative 399 + 18 new)
- B2 (E2+E4): 236 (19 + 217; E4 includes 216 attempt 1 + 1 resume)
- B3A (E5–E11): 387 (24 + 42 + 51 + 42 + 54 + 42 + 36 + 24 + 73)
- B4 (E12): 0 (analysis-only)
- B5 (E13+E14+E15): 379 (55 + 240 + 84)
- E8 (seed 42): 96 (48 ctrl + 48 treat)
- E8_FU (seed 43): 102 (54 ctrl + 48 treat)
- E8_FU2 (seed 44): 90 (48 ctrl + 42 treat)

**Total unique provider calls E0–E15:** **1,720**

**E12 analyzed subset:** 1,546 (23 artifacts; excludes E8_FOLLOWUP2 (90) and E15 (84) which did not exist when E12 ran).

**E16 excluded:** BLOCKED

---

## 4. Protected Artifact Checksums

**All 24 protected artifacts md5-identical** (verified by `tests/experiments/test_b3_batch.py::test_protected_artifacts_are_unchanged` — 1 passed)

| Artifact | MD5 (from `b3_batch.py::PROTECTED_ARTIFACTS`) |
|----------|-----------------------------------------------|
| `results/final/e1_research_fresh/result.json` | `b43932c36eaa3463ab0bc195977119ce` |
| `results/final/e1_research_fresh/e1_cache_seed_42.json` | `7eba3590ec76d1403ac512ef30ad5866` |
| `results/final/e1_research_fresh/e1_cache_seed_43.json` | `e0350e165f8bb2909f2ea89909bd4616` |
| `results/final/e1_research_fresh/e1_cache_seed_44.json` | `f3862dc01ba6d0cda9c85e4d0faff5f7` |
| `results/final/e1_research_fresh/e1_cache_baseline.json` | `8192e2a15dc1f88b708a3de101386264` |
| `results/final/e1_research_fresh/e1_recovery_manifest.json` | `13488e65f0a13d442ea1dec27c8d418b` |
| `results/final/e0_calibration/result.json` | `ab26a63abfa62e9edb67106791d69642` |
| `results/final/e0_calibration/config.json` | `18edeaa8b569d21054e5bee807f66380` |
| `results/final/e0_calibration/e0_cache.json` | `5f4555fe3ed90e1524770b9c6986a2bc` |
| `results/final/e2_static/result.json` | `2a86137390cfcf0ee491e7c61ab6de43` |
| `results/final/e2_static/config.json` | `9db706be56304b99099f4c1ce4d6fdba` |
| `results/final/e2_static/e2_cache.json` | `64988456984f26e433654f8a4bbf3950` |
| `results/final/e2_static/state.json` | `bc01d2858f0b280a7e717d855b7c49cd` |
| `results/final/e4_random_search/result.json` | `b03dc4fd3a10379b961983b23a081721` |
| `results/final/e4_random_search/config.json` | `2f3ed6df4687d941e98452e676cfa9df` |
| `results/final/e4_random_search/e4_cache.json` | `9abe9561e7d1a2edb55104d85d331ec4` |
| `results/final/e4_random_search/state.json` | `f8736adc2e763110ce047b232d5365f3` |
| `results/final/e4_random_search/resume.json` | `c9b41060a33b0d704c66acc95609f4a7` |
| `results/final/e4_random_search/failure.json` | `2c878deba08b37df289ce11b3638858b` |
| `results/review1_result.json` | `930630393618d801032eec055f37b13f` |
| `benchmarks/review1_tasks.yaml` | `b0bf8ed6eddb84a22f02d5cdcbc6276b` |
| `results/diagnostic_result.json` | `00e0e2955d2d12950eb4d7380e947cf6` |
| `results/research_result.json` | `e65cc0736612e9c58ca2218264f51c1f` |
| `results/phase12_opencode_pilot/result.json` | `1f38298cf8df6cff30e05f882606937f` |

**Verification:** `tests/experiments/test_b3_batch.py::test_protected_artifacts_are_unchanged` — 1 PASSED

---

## 5. No Accidental Overwrite Verification

- **No historical `result.json` modified:** All original artifacts byte-identical to pre-finalization state
- **New artifacts only:** E8_FOLLOWUP2 (new directories), E12 (new), E13 (new), E14 (new), E15 (new), final_research/ (new)
- **E8_FOLLOWUP2** created new isolated directories under `results/final/e8_preservation_followup2/`
- **No cache sharing** across compared arms or seeds (validity rule 3)
- **No E0/E1/E2/E4 artifacts touched** during later experiments (enforced by `B3_PROTECTED_OUTPUT_DIRS` and isolation checks)

---

## 6. No Fabricated Telemetry

- **All provider calls real:** Every call recorded in `llm_execution` corresponds to actual Ollama request
- **No synthetic fitness values:** All fitness scores from benchmark evaluation
- **Failed calls preserved:** E1 (1 HTTP 500), E4 (1 timeout), E11_pop_6 (1 timeout) — all recorded honestly
- **Retries recorded where known:** E1 retries UNKNOWN (documented); E4 retries 0; others 0
- **Token availability flag:** `tokens.available=true` only when provider reports; otherwise `unavailable_reason` set
- **E1 historical latency/tokens:** Explicitly marked "not reconstructable" — not fabricated
- **Cache-ON token caveat:** Documented as stale-duplicate-sample; never converted to per-call rates

---

## 7. No Unsupported Research Claims

| Claim Type | Status |
|------------|--------|
| "Evolutionary optimization improves over manual design" | **NOT CLAIMED** — E1 shows evolved < baseline |
| "Diversity preservation improves convergence" | **NOT CLAIMED** — Never triggered in 3 replications |
| "Cross-model generalization" | **NOT CLAIMED** — E16 BLOCKED |
| "Gene X is most important" | **NOT CLAIMED** — E14 descriptive only |
| "10-gen converges" | **NOT CLAIMED** — E15 single seed, descriptive |
| "Robustness R=0.9358 is significant" | **NOT CLAIMED** — k=3, descriptive only |
| "LLM-guided mutation better than random" | **NOT CLAIMED** — E6 descriptive, 2 fallbacks |
| "Crossover helps" | **NOT CLAIMED** — E7 descriptive only |
| "Population size X is optimal" | **NOT CLAIMED** — E11 descriptive only |

---

## 8. E8 Non-Triggering Limitation (Explicit)

**E8 (seed 42), E8_FOLLOWUP (seed 43), E8_FOLLOWUP2 (seed 44)**

| Run | Seed | Control Div (G1/G2) | Treatment Div (G1/G2) | Triggered? |
|-----|------|---------------------|----------------------|------------|
| E8 | 42 | 1.0 / 1.0 | 0.75 / 0.75 | No (0.75 ≥ 0.5) |
| E8_FU | 43 | 1.0 / 1.0 | 0.5 / 1.0 | No (0.5 ≮ 0.5) |
| E8_FU2 | 44 | 0.75 / 0.75 | 1.0 / 1.0 | No (1.0 ≥ 0.5) |

**Trigger condition:** Strict `diversity < 0.5` (engine-enforced)
**Result:** Never satisfied in three documented replications
**Preservation mechanism:** Implemented (2026-09-28) but empirically unexercised
**RQ-S4 / EXP-D:** **UNANSWERED** under tested configuration

---

## 9. E16 BLOCKED Status (Explicit)

- **Required model:** `qwen2.5:3b` (preferred) or `llama3.2:3b` (alternative)
- **Installed locally:** Only `qwen2.5:1.5b` (confirmed via `GET /api/tags` 2026-09-30)
- **Model pull:** Requires explicit per-session user approval (validity rules 6 & 7)
- **Infrastructure:** None (no module, driver, preflight, tests, authorization sheet)
- **Cross-model claims:** **UNAVAILABLE** — E16 not executed

---

## 10. Documentation Consistency

| Document | Status | Notes |
|----------|--------|-------|
| `docs/experiment.md` | ✅ Updated | E16 row BLOCKED/UNPERFORMED; E16 closure note; totals updated to exclude E16 |
| `docs/authorization.md` | ✅ Updated | §23 E16 BLOCKED added; §18 discrepancy noted by E12 |
| `README.md` | Pre-existing | Not modified during finalization |
| `context.md` | Pre-existing | Not modified during finalization |
| `WORKLOG.md` | Pre-existing | Not modified during finalization |
| `docs/architecture.md` | Pre-existing | Not modified during finalization |

---

## 11. Test Status

```
845 passed, 4 warnings (pre-existing Pydantic deprecation warnings)
0 unexpected failures
```

### Test Breakdown
- **E8_FOLLOWUP2 preparation tests:** Updated to post-execution assertions (24 passed)
- **Protected artifact tests:** 2 passed (24/24 md5-identical)
- **All other experiment tests:** Passed
- **Pre-existing warnings:** 4 (Pydantic V1 `@validator` deprecation in `src/evoagent/repo/patch.py` and `tests/repo/test_diagnosis_patch.py`)

### Known Pre-Existing Test Issue
- `tests/repo/test_evaluation.py` excluded via `--ignore` (collection issue, not related to finalization)

---

## 12. Git State

```
On branch main
Your branch is ahead of 'origin/main' by 2 commits.

Modified (tracked): 19 files
  - docs/experiment.md, docs/authorization.md, docs/architecture.md
  - docs/review1_demo.md, docs/review1_evidence.md
  - README.md, context.md
  - src/evoagent/agents/llm_executor.py
  - src/evoagent/evolution/engine.py, factory.py, mutation.py, result.py
  - src/evoagent/experiments/config.py, pilot.py, real_llm.py, research.py, runner.py
  - src/evoagent/llm/__init__.py, client.py, retry.py
  - tests/experiments/test_research.py

Untracked (new): 50+ files
  - New experiment infrastructure (E8_FOLLOWUP2, E12, E13, E14, E15, E8_FOLLOWUP)
  - New scripts (preflight, run, etc.)
  - New tests
  - New results/ directories
  - New final_research/ artifacts

No commits or pushes performed during finalization.
```

---

## 13. Final Artifacts Created During Finalization

| Path | Type |
|------|------|
| `results/final/final_research/RQ_EVIDENCE_SYNTHESIS.md` | Main synthesis document |
| `results/final/final_research/EXPERIMENT_STATUS_MATRIX.csv` | Machine-readable status table |
| `results/final/final_research/KEY_MEASURED_RESULTS.json` | JSON metrics summary |
| `results/final/final_research/LIMITATIONS_AND_UNAVAILABLE.md` | Documented limitations |
| `results/final/final_research/EVIDENCE_INVENTORY.json` | Complete artifact inventory |
| `results/final/final_research/INTEGRITY_AUDIT.md` | This document |

---

## 14. Final Confirmation

**ZERO new provider calls made during finalization.**  
**ZERO model pulls/downloads performed.**  
**ZERO authorization gates opened.**  
**ZERO historical result.json artifacts modified.**  
**ZERO commits or pushes.**

The EvoAgent project is **research-complete with documented limitations**.