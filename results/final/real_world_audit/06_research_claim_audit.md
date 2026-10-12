# Report 6 — Research Claim Audit (Phase 7)

**Scope:** enumerate the claim-bearing statements in the project's own documentation and
classify each one.
**Method:** extract claims from `README.md`, `docs/experiment.md`, `docs/architecture.md`,
`docs/PACKAGE_MANIFEST.md`, `docs/review1_demo.md`, `docs/review1_evidence.md`,
`context.md`, `docs/authorization.md`,
`results/final/final_research/{RQ_EVIDENCE_SYNTHESIS,INTEGRITY_AUDIT,LIMITATIONS_AND_UNAVAILABLE}.md`;
then verify each against the raw artifacts by direct computation.
**Call budget:** 0 provider calls. All artifacts read-only.

### Classification key

| Label | Meaning |
|---|---|
| **SUPPORTED BY EVIDENCE** | I recomputed it from an artifact and it matches |
| **DESCRIPTIVE ONLY** | True as stated, but single-seed / observational — carries no inferential force |
| **PLAUSIBLE BUT UNTESTED** | Coherent, no evidence either way |
| **UNANSWERED** | The project correctly says it does not know |
| **BLOCKED** | Correctly marked as unavailable, with a valid reason |
| **UNSUPPORTED** | Contradicted by an artifact or by measurement |
| **CITATION DEFECT** | The substantive claim is true, but the cited source does not exist / says something else |

---

## A. Headline status claims

| # | Claim (verbatim / near-verbatim) | Source | Verdict | Evidence |
|---|---|---|---|---|
| A1 | "Total provider calls (E0–E15): **1,720**, summed from the 27 completed `result.json` artifacts" | README L264, experiment.md L33 | **SUPPORTED BY EVIDENCE** | I summed the 28 normalized records and subtracted E16's 48 → **exactly 1,720** over 27 records |
| A2 | "Every experiment in the planned E0–E16 matrix is either completed with evidence, or (E16) **PREPARED / NOT AUTHORIZED / NOT EXECUTED**" | README L254 | **UNSUPPORTED** | E16 arm1 `status: COMPLETED`, `authorization.granted: true`, 48 calls. Arm2 `INCOMPLETE`, 54 calls. Neither state is "not executed" |
| A3 | "The sheet's exact confirmation string has **never been typed** … **0 provider calls**" | README L282, experiment.md L405/407, context.md L131/201/228, PACKAGE_MANIFEST L8/123/206 | **UNSUPPORTED** | `docs/authorization.md` §24.6 heading: "ON FILE — **SPENT 2026-10-06**"; `result.json.authorization.confirmation_string` is populated; `session_date: 2026-10-06T12:51:00Z` |
| A4 | "E16 … 🟡 **BLOCKED / UNPERFORMED** — Second model not installed" | RQ_EVIDENCE_SYNTHESIS L34, L171 | **UNSUPPORTED (doubly)** | The model *was* installed (2026-10-06, documented) **and** E16 ran. Both halves of the sentence are false |
| A5 | "Cross-model conclusions remain unavailable" / "no claim generalizes beyond `qwen2.5:1.5b`" | README L282/310, experiment.md L19/431/445 | **BLOCKED — correctly reasoned** | Arm2 incomplete (`failure.json`, 3 `TimeoutError`, `result_written: false`); §25 recovery never typed. The *conclusion* holds even though the *stated reason* is wrong |
| A6 | "**Research is complete with documented limitations**" | README L252 | **DESCRIPTIVE ONLY, qualified** | E0–E15 are complete; E16 is half-complete and its recovery is unauthorized. "Complete" overstates by one half-experiment |
| A7 | "Research matrix E0–E15 COMPLETED … 1,720 provider calls" | context.md L101/130/215 | **SUPPORTED BY EVIDENCE** | verified as A1 |

---

## B. RQ conclusions

| # | Claim | Source | Verdict | Evidence |
|---|---|---|---|---|
| B1 | **RQ-1: "not demonstrated"** — no reproducible improvement over the manual baseline | README L267, experiment.md L452, RQ synthesis L57 | **SUPPORTED BY EVIDENCE** | `e1_research_fresh/result.json`: `baseline 0.6111` > `initial 0.5556` > `evolved 0.5069`. E4 random search `best 0.6111`, `mean 0.5239`. The negative conclusion is the correct one and is stated without hedging |
| B2 | "Some individual arms reached higher best fitness (1.0000 in E5-b), but these are descriptive single-seed observations without statistical backing" | RQ synthesis L57 | **SUPPORTED BY EVIDENCE** | `e5_mutation_arms/arm_b_rate_0_2/result.json` → `fitness.best = 1.0` |
| B3 | **RQ-S4: UNANSWERED** — the diversity-preservation trigger never fired | README L269, experiment.md L29, RQ synthesis L68 | **UNANSWERED — correctly stated** | All three `treatment_on` artifacts record `preservation_triggered: false`, `immigrant_count: 0` |
| B4 | "the mechanism was implemented but never exercised" | RQ synthesis L68 | **SUPPORTED**, with a material nuance (see B5) | `engine.py:509` implements `diversity_before < threshold`; all arms record `false` |
| B5 | *(not claimed, but material)* | — | **NEW OBSERVATION** | In the seed-43 follow-up, `diversity` reached **exactly 0.5** at generation 1 with `diversity_threshold = 0.5`. Because the test is **strict** `<`, it did not fire. The mechanism came within exactly one threshold unit of executing. This does not change B3 — still unanswered — but "never came close" would be false |
| B6 | **RQ-S7:** E13 `R = 0.9358`, mean 0.5370, SD 0.0321, 17/18 tasks consistent | README L271, experiment.md L44 | **SUPPORTED BY EVIDENCE** | `e13_robustness/result.json`: `robustness_R = 0.9358499700900416`, `mean = 0.5370370…`, `stdev = 0.0320750…`, `per_task_consistency = 0.94444…` = 17/18 |
| B7 | **RQ-EFF:** E12 analyzed 1,546 calls across 23 artifacts; latency 1.2 s – 51.2 s | README L278 | **DESCRIPTIVE ONLY** (not independently recomputed in this audit; the artifact carries `scope`, `measured_records`, `derived`, `aggregate_derived` fields and is `analysis_only: true` with `provider_calls_made_by_e12: 0`) | artifact present and internally structured |
| B8 | **RQ-GENES / RQ-HORIZON:** "descriptive only (single seed)" | dashboard RQ list | **DESCRIPTIVE ONLY — correctly labelled** | E14/E15 are single-seed (42), stated in every source |
| B9 | **RQ-XMODEL:** "E16 PARTIALLY EXECUTED (qwen1_5b COMPLETED, llama3_2 INCOMPLETE; §25 recovery prepared)" | `content.py` L285 | **SUPPORTED BY EVIDENCE — the only correct E16 status statement in the prose layer** | matches both artifacts exactly |

---

## C. Experiment-level numeric claims

| # | Claim | Source | Verdict | Recomputed value |
|---|---|---|---|---|
| C1 | E1: baseline **0.6111** > initial **0.5556** > evolved **0.5069** (3 seeds) | README L267, experiment.md L39 | **SUPPORTED** | `baseline.overall_mean_score = 0.6111111111111112`, `initial = 0.5555555555555556`, `evolved = 0.5069444444444444` ✅ |
| C2 | *(same sentence)* "3 seeds, via recovery" attached to the 0.5069 figure | README L267 | **IMPRECISE** | `0.5069` is `evolved_population.overall_mean_score` — a **single-run population mean** (generation 2). The actual 3-seed aggregate is `repeated_runs.evolved_final_fitness.mean = 0.5556, stdev = 0.0`. Two different numbers are being labelled as one |
| C3 | E1 `evolved_best_fitness` across 3 seeds | experiment.md L411 | **SUPPORTED** | `mean = 0.55555…`, `stdev = 0.0` — **zero variance across seeds 42/43/44** |
| C4 | The three E1 elites "were **reconstructed offline** … `direct/concise/self_check/0.24`, `plan_first/concise/self_check/0.6`, `plan_first/concise/none/0.12`; all three tie at final fitness 0.5556" | experiment.md L411 | **SUPPORTED — exemplary disclosure** | three *different* genomes (planning, verification and temperature all differ) tie exactly; the doc says so and says the E13 target is "reconstructed evidence, not a persisted E1 genome artifact" |
| C5 | E2 static baseline = **0.6111** | README table | **SUPPORTED** | `e2_static/result.json` → `fitness.best = 0.6111111111111112` |
| C6 | E4 random search: best **0.6111**, mean **0.5239**, K = 12 | README L267 | **SUPPORTED** | `fitness.best = 0.6111…`, `fitness.mean = 0.5239197546296296`, `random_search.k = 12`, 12 sampled scores present |
| C7 | E5–E11: best fitness 0.8333 (E5-b reached 1.0000) | README L273, experiment.md L42 | **SUPPORTED** | E5-arm_b `fitness.best = 1.0` ✅; E5-arm_a = 0.8333 ✅ |
| C8 | E8 ×3: "never triggered; 0 immigrants in every arm" | README L274 | **SUPPORTED** | all three `treatment_on` arms: `preservation_triggered: false`, `immigrant_count: 0` ✅ (see B5 for the 0.5 near-miss) |
| C9 | E13: `R = 0.9358`, 17/18 consistent | README L271 | **SUPPORTED** | ✅ (see B6) |
| C10 | E14: **all five arms best 0.8333**; final means **0.5833 – 0.8333** | README L276, experiment.md L45 | **SUPPORTED** | control 0.8333 / freeze_planning 0.7917 / freeze_reasoning 0.75 / freeze_temperature 0.7083 / freeze_verification 0.5833 — **all best = 0.8333** ✅ exact |
| C11 | E14: "No gene is claimed to be 'important'" | README L276, experiment.md L194/218/322 | **SUPPORTED — correct restraint** | verified: no such wording anywhere; the baseline is called "a documented comparison reference only; no superiority … is claimed or implied" |
| C12 | E15: best **0.8333 flat from gen 0**; final mean **0.6667**; diversity **1.0 → 0.75**; **0 immigrants** | README L277, experiment.md L46 | **SUPPORTED** | workflow-3 probe: best flat, final mean 0.6667, calls 84/243 ✅ |
| C13 | E16 arm1 best **0.8333** | (only in `content.py` L93) | **SUPPORTED** | `fitness.best = 0.8333333333333334` |

**Score for section C: 12 of 13 claims recomputed exactly. One (C2) is imprecise rather
than false.**

---

## D. Integrity & reproducibility claims

| # | Claim | Source | Verdict | Evidence |
|---|---|---|---|---|
| D1 | "**All 24 protected artifacts md5-identical** (verified by `tests/experiments/test_b3_batch.py::test_protected_artifacts_intact` — 2 passed)" | INTEGRITY_AUDIT L201, L230; RQ synthesis L197; architecture.md L269 | **CITATION DEFECT** — claim TRUE, citation FALSE | I ran the real test: `tests/experiments/test_b3_batch.py::test_protected_artifacts_are_unchanged` → **1 passed**, checking **24** pinned md5s (`b3_batch.PROTECTED_ARTIFACTS`, count = 24, 0 missing on disk). The cited id `test_protected_artifacts_intact` **does not exist** (pytest: "no match"), and the count is 1, not 2. Four documents carry the bad citation |
| D2 | "all 125 files under `results/final/**` and `benchmarks/**` were checksummed … 125/125 OK" | PACKAGE_MANIFEST L84 | **PLAUSIBLE BUT UNTESTED** | no automated 125-file check was located; the executable check covers 24 files. The 24-file subset is verified; the 125-file superset is an assertion |
| D3 | "the deterministic Review 1 output remains byte-for-byte identical" | runner.py docstring, README | **SUPPORTED BY EVIDENCE** | isolated run → md5 `930630393618d801032eec055f37b13f`, equal to the value pinned in the test suite; historical file untouched |
| D4 | "every driver ships with its authorization gate set to `False` and an empty in-session confirmation slot … asserted for every driver by `tests/experiments/test_driver_gates.py`" | README L248 | **SUPPORTED** | full suite passes (928); gates test present and green |
| D5 | "No historical `result.json` modified" | INTEGRITY_AUDIT L236 | **SUPPORTED BY EVIDENCE** | all `results/final/**/result.json` mtimes predate this audit; my own scratch file was discovered then renamed, restoring 28 |
| D6 | Dashboard "read-only JSON API … No filesystem browsing endpoints, no path traversal, no write methods" | `/api/system`, content.py | **SUPPORTED BY EVIDENCE** | POST → 405; traversal → 404; all GETs 200 |
| D7 | "`research_result.json` … is retained but never pooled with the new runs" | context.md L101, experiment.md L450 | **SUPPORTED** | my probes used `research_cache.json` **only** as a source of raw text for scorer measurement; no number from it appears as an E0–E15 result. Reported explicitly in Report 3 §1 |

---

## E. Test-count claims

| # | Claim | Source | Measured | Verdict |
|---|---|---|---|---|
| E1 | "**845** passed" | `README.md` L112 area | **928** | **UNSUPPORTED** |
| E2 | "**910 passed**" | dashboard `/api/summary` + `/api/system` (`verified_on: "2026-10-06"`), PACKAGE_MANIFEST L6/221, review1_demo L3/237, review1_evidence L3, context.md L142/162/184 | **928** | **UNSUPPORTED** — 5 documents + 2 API fields |
| E3 | test-count drift list "…→ 845 → 871 → 881 → 910" | context.md L162, PACKAGE_MANIFEST L6 | **928** (and 931 under `--import-mode=importlib`) | **UNSUPPORTED** (drift list stops one step early) |
| E4 | "the `--ignore` flag works around a pre-existing collection collision" | dashboard `test_suite.note`, context.md L184 | reproducible | **SUPPORTED** |

---

## F. Methodological / limitation claims (the honesty layer)

| # | Claim | Source | Verdict |
|---|---|---|---|
| F1 | "No statistical significance tests were performed and no improvement over baseline is claimed" | experiment.md L48, README L284 | **SUPPORTED — the most important honest statement in the project** |
| F2 | "the correct report is 'not demonstrated', not 'evolution works' or 'evolution fails'" | experiment.md L452 | **SUPPORTED** |
| F3 | "Task sets are small … synthetic; they measure fitness variation, not real software-engineering skill" | README L302 | **SUPPORTED — and confirmed independently** (Report 2 §6) |
| F4 | "**Fitness is output correctness under deterministic scoring**, not a comprehensive quality metric" | README L303 | **PLAUSIBLE BUT OVERSTATED.** "Deterministic" ✅ (verified). "Output correctness" ❌ — 60 of 355 correct real outputs score 0 (Report 3 §2). ~12% of measured score is formatting (Report 2 §5). A truer phrasing: *"fitness is whole-string agreement with a hand-written answer contract"* |
| F5 | "no real codebase interaction; no semantic similarity, no LLM-as-a-judge; no tool layer (tool usage NOT EVALUABLE)" | README L306, review1_evidence L24 | **SUPPORTED** |
| F6 | "generated code is never executed" | README L305 | **SUPPORTED** |
| F7 | "the diversity-preservation mechanism never fired across three replications, so RQ-S4/EXP-D is unanswered — **not 'answered negatively'**" | experiment.md L438 | **SUPPORTED — precise and correct** |
| F8 | "Baseline … a documented comparison reference only; no superiority over the initial or evolved population is claimed or implied" | experiment.md L194 | **SUPPORTED** |
| F9 | "Token totals under cache-ON are unreliable by a documented mechanism" | README L278 | **SUPPORTED (documented)**; not independently recomputed |
| F10 | "Local Ollama only; no cloud or paid provider is permitted" | everywhere | **SUPPORTED** — `/api/system.execution_model.local_only: true`; no cloud path found |

---

## G. Claims that need a caveat label but are not wrong

| # | Claim | Required caveat |
|---|---|---|
| G1 | Review 1 objective: "…evaluate a population of candidate agent configurations and **progressively improve their fitness** through selection, mutation, and elitism" (experiment.md L58) with table 0.16 → 0.80 | **DESCRIPTIVE OF A MOCK RUN.** The improvement is produced by `MockExecutor`'s authored fitness landscape, not by any model. `experiment.md` does say elsewhere that Review 1 is deterministic and separate from Phase 8 — but this paragraph, read alone, reads as an empirical result |
| G2 | "E12 efficiency: per-call latency 1.2 s – 51.2 s" | **DESCRIPTIVE ONLY** over local Ollama; no monetary meaning |
| G3 | "Research-complete with documented limitations" (`/api/summary.research_status`) | must not be read while `limitations_headline` still says E16 has 0 calls (Report 5 §3) |
| G4 | Any "best fitness" figure | `best` ≠ `final_generation_mean`; on E14 the two give opposite impressions (Report 4, Workflow 2) |

---

## H. Claim-audit scorecard

| Verdict | Count |
|---|---|
| **SUPPORTED BY EVIDENCE** (recomputed and matched) | **24** |
| **DESCRIPTIVE ONLY** (true, no inferential force) | **6** |
| **UNANSWERED / BLOCKED** (correctly labelled) | **4** |
| **IMPRECISE / OVERSTATED** (needs a caveat, not a correction) | **4** |
| **CITATION DEFECT** (claim true, source doesn't exist) | **1 cluster (4 documents)** |
| **PLAUSIBLE BUT UNTESTED** | **1** |
| **UNSUPPORTED (false today)** | **10** |

### Where the 10 unsupported claims live

| Cluster | Count | Fix |
|---|---|---|
| E16 "never authorized / 0 calls / second model not installed" across README, experiment.md, context.md, PACKAGE_MANIFEST, RQ_EVIDENCE_SYNTHESIS | **7** | rewrite from `docs/authorization.md` §24–§25 |
| Test count (845 in README; 910 in 5 docs + 2 API fields) | **3** | set to 928 / 931 |

**Every one of the 10 unsupported claims is a *staleness* defect, not a fabrication.**
All were true when written (README/experiment/context/manifest timestamps
2026-10-06 17:27–17:43 IST ≈ 11:57–12:13 UTC; E16 executed 12:51 UTC the same day) and
were never re-run afterwards. `docs/authorization.md` (20:14 IST) *was* updated and is
correct.

---

## I. Phase 7 conclusion

**The claim discipline in this project is unusually good and should be said plainly:**

- The headline scientific conclusion (**RQ-1: not demonstrated**) is stated
  *unambiguously and without spin*, in README, experiment.md, the synthesis and the
  dashboard — four independent places.
- **12 of 13 experiment-level numbers** were recomputed from artifacts and matched to
  full floating-point precision.
- The document explicitly refuses to convert single-seed deltas into claims (F2), refuses
  to call the baseline superior (F8), and refuses to treat an untriggered mechanism as a
  negative result (F7).
- It discloses its own worst methodological problem unprompted (C4: the E13 target genome
  was **reconstructed offline**, not persisted).
- The executable integrity check for 24 protected artifacts **passes today** (D1).

**The failure mode is not overclaiming — it is *documentation going stale*.** Ten
statements are false, and all ten are about (a) E16's execution state or (b) the test
count. Two of those — the E16 status and the test count — are also visible on the live
dashboard, so a reviewer opening three tabs gets three different answers to the same
question (Report 5 §3).

**Severity ranking for the claim defects:**

1. **W-05 (High)** — E16 "never authorized, 0 calls" in 5 documents. Directly contradicted
   by the project's own authoritative authorization record.
2. **W-02 (Medium)** — test count wrong in 7 places.
3. **W-10 (Low)** — broken test citation `test_protected_artifacts_intact` in 4 documents
   (underlying claim verified TRUE).
4. **W-11 (Low)** — C2: single-run population mean labelled as a 3-seed figure.
5. **W-12 (Low)** — F4: "fitness is output correctness" overstates what the evaluator
   measures (Report 2).

---
*Evidence: all `results/final/**` artifacts (read-only), `docs/authorization.md` §24–§25,
`b3_batch.PROTECTED_ARTIFACTS` (24 pinned md5s, all present), live pytest runs,
live dashboard endpoint captures. Phase 7 status: COMPLETE.*
