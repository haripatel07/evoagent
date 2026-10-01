# EvoAgent — Project Context

> **Purpose:** This file is the canonical, current-state source of truth for AI coding agents working on the EvoAgent minor project. Read this file before modifying, creating, or deleting project code.
>
> Historical/planning material from the original project context (initially stored as `context(1).md`) is preserved there and untouched. This file records the *current* architecture, verified status, and honest limits of the implementation.

---

## 1. Project Identity

**Project Name:** EvoAgent

**Full Title:** Evolutionary Framework for Autonomous Generation and Optimization of AI Agents

**Project Type:** B.Tech AIML Minor Project (Academic Year 2026–27, 7th Semester, AIML401)

**Team Size:** 3 members

**Repository:** `haripatel07/evoagent` (branch `main`)

**Research question:**

> Can evolutionary optimization automatically discover LLM-agent configurations that perform better, are more robust, or are more efficient than static and manually configured agents?

EvoAgent represents an AI-agent configuration as a **genome**, evaluates candidate genomes against deterministic benchmark tasks, and evolves the population through fitness evaluation, tournament selection, mutation, and elitism. The core research contribution is *evolutionary optimization of AI-agent configurations through automated, deterministic evaluation* — not a prompt optimizer, a chatbot, a generic RAG system, or an autonomous agent platform.

---

## 2. Current Architecture (implemented and verified)

```text
Benchmark Tasks
      |
      v
  Population (agent genomes)
      |
      v
  Executor
    +-- MockExecutor   (deterministic; default; tests/reproducibility)
    +-- LLMExecutor    (real OpenAI-compatible provider; optional; guarded)
            |  guardrail stack (outer -> inner) when configured:
            |    RetryingLLMClient -> CachingLLMClient -> BudgetedLLMClient
            |    -> OpenAICompatibleClient
      |
      v
  Evaluator  (deterministic TaskScoring: exact / accepted / contains / json_keys)
      |
      v
  Fitness    (mean task score, normalized 0.0-1.0)
      |
      v
  Selection (tournament) -> Mutation -> Elitism -> Next Generation (repeat)
```

**Modules (all in `src/evoagent/`):**

| Layer | Files | Purpose |
|---|---|---|
| Agents | `agents/` | `Agent`/`AgentConfig`, `AgentGenome`, prompt builders, `MockExecutor`, `LLMExecutor`, `AgentExecutor` interface |
| LLM | `llm/` | `LLMSettings` (env-driven), `LLMClient` ABC, `OpenAICompatibleClient` (stdlib HTTP), `LLMExecutionConfig`, budget/cache/retry guardrails |
| Benchmarks | `benchmarks/` | Task model + scoring contract, YAML loader with integrity checks; four task files (see §3) |
| Evaluation | `evaluation/` | `Evaluator` (deterministic scoring modes), `FitnessCalculator`, `EvaluationResult` |
| Evolution | `evolution/` | `Population`/`PopulationFactory`, `TournamentSelector`, `GenomeMutator`, `EvolutionEngine`, results, diversity metric |
| Experiments | `experiments/` | `ExperimentConfig`, `ExperimentRunner`, smoke / real_llm / research runners, research metrics, pilot (Phase 12, small) |
| Dashboard | `dashboard/` | Read-only `ResultLoader`, `Registry`, lightweight stdlib HTTP `api_server` (GET only), static frontend |
| Repository layer | `repo/` | Phase 10 diagnosis/patch/evaluation/workflow scaffolding (allowlisted, bounded; not executing arbitrary generated code) |

**Execution guardrails (real-LLM path, `LLMExecutionConfig`):**
`max_calls` (hard per-run budget), `max_retries`/`retry_delay_seconds`, `use_cache`/`cache_path`, `timeout_seconds`. `LLMExecutor.execution_stats()` reports successful/failed calls, retries, cache hits/misses, and budget usage.

---

## 3. Benchmark Layers (all additive; Review 1 is frozen)

| File | Tasks | Categories | Status |
|---|---|---|---|
| `benchmarks/review1_tasks.yaml` | 5 (`coding_001`..`coding_005`) | arithmetic / string / python | **FROZEN PROTECTED ARTIFACT** |
| `benchmarks/smoke_llm_tasks.yaml` | 2 (`smoke_001`, `smoke_002`) | arithmetic / python | unchanged |
| `benchmarks/research_tasks.yaml` | 18 | 6 research categories | additive, deterministic partial-credit scoring |
| `benchmarks/code_ai_tasks.yaml` | 10 | 8 code-capability categories (`code_ai` tags) | additive, no code execution |

`coding_001` in `benchmarks/review1_tasks.yaml` is the arithmetic task: `print(2 + 3 * 4)` → answer `14` (category `arithmetic`, difficulty 1).

---

## 4. Phase Status (verified, honest)

Labels used throughout this repository: **VERIFIED**, **INCOMPLETE**, **UNPERFORMED**, **BLOCKED**, **FUTURE WORK**.

| Phase | Scope | Status |
|---|---|---|
| Review 1 (0/1) | Core evolutionary framework (genome, population, executor, evaluator, fitness, selection, mutation, elitism, engine, runner) | VERIFIED — deterministic MockExecutor, seed 42, best 1.00 / avg 0.16→0.80; `results/review1_result.json` frozen |
| 5 | Real AI agent layer (`Agent`, `AgentConfig`, `LLMExecutor`, `LLMClient`) | VERIFIED (network-free tests) |
| 6A | Real-LLM guardrails (budget, retry, cache, timeout, stats) | VERIFIED (network-free tests) |
| 6B | Real-LLM smoke experiment (runner + CLI + tests) | INCOMPLETE — no artifact shows a genuine live-provider smoke run; `results/smoke_llm_result.json` shows cache-only stats (0 successful live calls) |
| 6C | First real-LLM evolution experiment (runner + CLI + tests) | INCOMPLETE — no artifact shows a genuine live-provider Phase 6C run; `results/real_llm_result.json` shows cache-only stats (0 successful live calls). Historical claims that this file proves live execution are contradicted by the artifact — see §8. |
| 7A | Research benchmark (18 tasks) | VERIFIED |
| 7B | Code/AI capability benchmark (10 tasks) | VERIFIED |
| 8 | Research protocol (Phase 8A) + RQ infrastructure | Phase 8A VERIFIED (infrastructure); **RQ1 evidence from E1 (2026-09-27, `COMPLETED_VIA_RECOVERY`)** — baseline/initial/evolved over 3 seeds in `results/final/e1_research_fresh/result.json`, conclusion pending B4 analysis (no improvement observed); RQ2–RQ6 still INCOMPLETE / UNPERFORMED (mock-only placeholders `results/phase8_rq*.json`) plus one genuinely-executed earlier artifact `results/research_result.json` (54 live calls, `oc/big-pickle` @ 127.0.0.1:20128, pop 2, single run). No real-LLM conclusions for RQ2–RQ6. |
| 9 | Mutation strategy + diversity metric | VERIFIED (descriptive metric only, no significance claims) |
| 10 | Repository-level diagnosis/patch/evaluation scaffolding | VERIFIED (staged implementation; no arbitrary generated-code execution; allowlisted) |
| 11 | Dashboard + API (read-only, GET-only, stdlib HTTP) | VERIFIED |
| 12 | Finalization / research-status audit + authorized small pilot | Stage 1 audit VERIFIED; Stage 2 first attempt BLOCKED before any call (preserved reason below); Stage 3 halted-pilot analysis VERIFIED; Stage 4A auth-gate diagnosis VERIFIED; Stage 4B authorization design VERIFIED; Stage 5 pilot entry-point + repair + authorized execution **COMPLETED** (2026-09-22, `results/phase12_opencode_pilot/`); further real-LLM experiments UNPERFORMED (planned, see §13) |

**Phase 12 Stage 2 stopped-state record (preserved, still true for that attempt).** The first Stage 2 attempt was stopped before any call with the preserved reason `security_classifier_denied_execution_authorization_not_established`; `results/phase12_stage2_pilot/` records that honest stopped state (0 calls, no fabricated metrics). A later, separately authorized run under `docs/authorization.md` completed successfully and is recorded in `results/phase12_opencode_pilot/` (see §6 and §12). The stopped-state artifact is historical evidence of the block, not the current pilot status.

---

## 5. External Authorization / Classifier Limitation (verified fact)

- **There is no dedicated security-classifier implementation in this repository.**
- There is no legitimate, documented authorization workflow in the repository.
- The only repository reference to an `Authorization` header is `src/evoagent/llm/client.py` (line ~113), which sends `Authorization: Bearer <api_key>` to OpenAI-compatible providers. That is provider authentication, **not** an execution-authorization gate.
- The earlier halted pilot was stopped by an external/non-documented authorization mechanism. The exact observable reason is recorded verbatim in `results/phase12_stage2_pilot/result.json`: `security_classifier_denied_execution_authorization_not_established`.
- Per project policy: **real-LLM execution must not begin without explicit user authorization.** The OpenCode-based checkpoint in `docs/authorization.md` is now **ACTIVE and has been successfully used once** (the Phase 12 OpenCode pilot, 2026-09-22).
- No local confirmation bypasses or weakens any external classifier. If execution is blocked, OpenCode stops and reports the exact observable reason; it does not retry automatically.

---

## 6. Real-LLM Execution Status

| Item | Status |
|---|---|
| Phase 12 Stage 2 first attempt | BLOCKED before calls (0 calls attempted; preserved reason `security_classifier_denied_execution_authorization_not_established`) |
| Phase 12 OpenCode pilot (authorized, 2026-09-22) | **COMPLETED** — 3 successful / 0 failed local Ollama calls, budget 3/5, cache 0/0, fitness 0.0 honestly recorded, `authorization.granted=true`; artifact `results/phase12_opencode_pilot/result.json` |
| Evidence of genuine live-provider Phase 6B/6C runs | **UNPERFORMED** — result artifacts record cache-only statistics (0 successful live calls) |
| Genuinely executed real-LLM artifact (historical) | `results/research_result.json` — 54 successful calls via `oc/big-pickle` @ `http://127.0.0.1:20128/v1` (historical, retained) |
| Larger real-LLM experiments (Phase 8 studies, sweeps, research protocol) | **UNPERFORMED** — planned as experiment matrix E0–E16 under `docs/experiment.md`, pending engineering A1–A14 and per-batch authorization |
| Cross-model comparison (second local model) | **BLOCKED** — only `qwen2.5:1.5b` is installed; a second model requires user approval + `ollama pull` |
| Cloud / paid APIs | Not used in any phase whose results are presented as verified. NVIDIA API was probed/validated for Phase 8 but produced no completed research result (376 transient failures recorded; infrastructure-only). **No cloud or paid fallback is permitted going forward.** |
| Claims of evolutionary improvement | **NONE** — no completed multi-generation real-LLM run supports an improvement claim. The pilot is a single-task, one-generation run with fitness 0.0 and makes no improvement claim. |

---

## 7. Running Safe / Read-Only Functionality (no LLM calls)

The default deterministic path never contacts any LLM provider:

```bash
python -m pytest -q --ignore=tests/repo/test_evaluation.py   # 427 passed (excludes the pre-existing collection error, see §10)
python -m evoagent                                            # Review 1 deterministic experiment (MockExecutor, seed 42)
python scripts/plot_review1_results.py                        # fitness chart
python scripts/analyze_research_results.py                    # research artifact analysis (read-only)
python -m evoagent.dashboard.api_server                       # read-only dashboard API (GET only, localhost)
```

Reading benchmark/result artifacts (`.yaml`, `results/*.json`) is read-only and safe.

**Any real-LLM run requires:** (1) explicit current-session user authorization (see `docs/authorization.md`), (2) `EVOAGENT_LLM_MODEL` + a local provider such as Ollama at `http://localhost:11434`, and (3) the guardrails of the chosen runner. No cloud/paid fallback is permitted.

---

## 8. Known Documentation–Artifact Contradictions (to keep corrected)

Older documentation contains claims not supported by the result artifacts. These have been corrected in-place where applicable; the historical files retain the facts below:

- `results/real_llm_result.json`: `successful_calls=0`, `cache_hits=21`, `budget_used_calls=0` while recording fitness 1.00. It does **not** by itself prove a live provider run; earlier text claiming live execution is contradicted by the artifact.
- `results/smoke_llm_result.json`: `successful_calls=0`, `cache_hits=13`, `budget_used_calls=0`. No live-provider smoke run is evidenced.
- Test counts changed across phases (251 → 310 → 319 → 329 → 336 → 348 → 372 → 400 → 427 excluding the pre-existing `tests/repo/test_evaluation.py` collection error). Always verify by running the suite.

---

## 9. Real-LLM Results Status (honest)

One authorized real-LLM result exists: the Phase 12 OpenCode pilot (`results/phase12_opencode_pilot/`, 2026-09-22) — local Ollama, `qwen2.5:1.5b`, task `coding_001`, pop 2, gen 1, seed 42, 3 successful / 0 failed calls, fitness 0.0. It is a plumbing/authorization proof, **not** a research result: single task, single generation, no baseline comparison, no improvement claim.

Until multi-generation real-LLM research runs are executed under per-batch authorization and their metrics verified, the repository must:
- record zero fabricated results,
- label outcome status honestly (VERIFIED / INCOMPLETE / UNPERFORMED / BLOCKED / FUTURE WORK),
- never present MockExecutor or cache-only output as a genuine experiment,
- never claim completion of real-LLM research without actual verified execution evidence,
- never present the pilot's fitness 0.0 as evidence for or against evolutionary improvement.

---

## 10. Known Pre-existing Test Issue (must remain documented)

`tests/repo/test_evaluation.py` cannot be collected by pytest because its module basename `test_evaluation` collides with `tests/evaluation/test_evaluation.py` (import-file mismatch). Running `pytest -q` raises one collection error in `tests/repo/test_evaluation.py`; running with `--ignore=tests/repo/test_evaluation.py` currently yields **427 passed**. This issue is pre-existing, documented across Phases 11–12, and intentionally left unchanged.

---

## 11. Engineering Principles (preserved from original context)

- Prefer small, incremental, reversible changes; do not rewrite working modules.
- Dependency injection for LLM clients and executors; no hard-coded API keys or benchmark paths.
- Deterministic evaluation over LLM-as-a-judge. Approval/cancellation must never be inferred.
- Reproducibility: record model, benchmark identity, seed, population/generations, mutation config, guardrails, timestamp.
- Validate every boundary. Never execute arbitrary LLM-generated code.
- A feature is done only when implemented, tested, documented, and verified by an actual test run (`pytest`).

## 12. Next Permitted Action

The Phase 12 OpenCode pilot **has been executed** under explicit per-session user authorization (2026-09-22): local Ollama only, `qwen2.5:1.5b`, task `coding_001`, pop 2, gen 1, seed 42, budget 5, timeout 30s, retries 1, cache disabled, output `results/phase12_opencode_pilot/`. Result: `status=COMPLETED`, 3 successful calls / 0 failed, budget 3/5 used, best fitness 0.0 honestly recorded (no improvement claim; single-task one-generation pilot). Full facts in WORKLOG.md (2026-09-22 entry) and `results/phase12_opencode_pilot/result.json`.

Any further real-LLM execution (larger budgets, more generations, cross-model comparison) requires a **new** explicit per-session authorization against a fresh sheet in `docs/authorization.md`; approval is never inferred, and cloud/paid fallback remains forbidden.

## 13. Project Completion Cycle (Phases A–I) — current position

The original completion plan is tracked as Phases A–I. Current position:

| Phase | Scope | Status |
|---|---|---|
| A | Documentation/implementation audit (completion matrix) | **COMPLETED** (2026-09-22) — full RQ/EXP/BASE/P8/P12/SC status matrix delivered |
| B | Engineering gap plan + master experiment matrix | **COMPLETED** (2026-09-22) — engineering items **A1–A14** and experiment matrix **E0–E16** (batches B0–B6) delivered as design; nothing in A1–A14 or E0–E16 has been implemented or executed |
| C | Documentation reconciliation | **COMPLETED** (2026-09-22) — 7 docs reconciled |
| D (engineering batches) | Engineering A1–A14 in batches D1–D5 (tests + engineering only; no LLM) | **COMPLETED** (2026-09-22) — D1 (A3, A4 diversity recording, A5 lineage) 372; D2 (A1, A6 failure analysis) 400; D3 (A8–A11) 427; D4 (A2/A12/A13) 464; D5 (A7/A14) 514 tests; Phase-D doc reconciliation + WORKLOG D4/D5; **STOP** — Batch B0/E0 prepared, not executed; needs fresh authorization sheet |
| D (original-plan batches) | Per-batch authorization gate + execution batches B0–B6 | **B0 / E0 COMPLETED** (2026-09-22, authorized local Ollama); B1 partially executed (E1 recovery, E2, E4); **B3A AUTHORIZED + EXECUTED 2026-09-28** (§14, exact in-session confirmation): **8/9 Group A arms COMPLETED, `e11_pop_6` INCOMPLETE** (`failure.json`, 1 non-retryable 60 s timeout; re-run needs a new authorization), batch **387/685** calls (§13 superseded); the 6 reuse arms are Group B — controls now COMPLETED → REUSABLE but UNPERFORMED/needs its own sheet — and E8 is excluded/BLOCKED; the rest UNPERFORMED — each needs a fresh per-session authorization sheet |
| E–I | Experiments E0–E16, analysis, final report | **E0 COMPLETED** (2026-09-22, instrumentation calibration only); **E1 previous attempt PARTIALLY EXECUTED / ABANDONED AS PRIMARY RESEARCH EVIDENCE** (2026-09-22, 295 cached responses preserved as incident evidence only; baseline never ran; no result.json); **fresh E1 AUTHORIZED_RUN_FAILED** (2026-09-23: 396 cached entries across seeds 42/43/44; 1 failed provider call rejected validation; baseline never ran; no result.json); **E1 RECOVERY EXECUTED** (2026-09-27: `results/final/e1_research_fresh/result.json`, `COMPLETED_VIA_RECOVERY`, 414 ok / 1 preserved historical failure, budget **417/669**, baseline 18 entries, seed caches byte-identical); **E2 + E4 COMPLETED** (2026-09-27, authorization batch B2 with the §12 E4 resume; E2 19/21 calls, E4 217/219 calls, combined 236/240; attempt 1 of E4 failed honestly and is preserved in `failure.json`); E5–E11 **SPLIT + EXECUTED** (2026-09-28, batch **B3A**, `docs/authorization.md` §14): **8/9 Group A arms COMPLETED** (e5_a 24/75, e5_b 42/75, e6 51/85, e7_b 42/75, e9_0.4 54/75, e10_e0 42/75, e10_e2 36/75, e11_p2 24/39), **`e11_pop_6` INCOMPLETE** (`failure.json`, 72/111 spent, no result.json; new authorization needed to re-run), batch **387/685**; **Group B** = 5 reuse arms, controls now COMPLETED → **REUSABLE** (0 calls under a future sheet, never inside the 685) but **UNPERFORMED**; **E8 §17 EXECUTED (2026-09-28, seed 42) — NON-TRIGGERING** (diversity 0.75, 0 immigrants); **E8 §18 PREPARED (seed 43 replication) / UNPERFORMED** — designed to cross threshold 0.5; original E8 results preserved; old B3 `e8_arm_b` BLOCKED/excluded; **E13 EXECUTED (§19, 2026-09-29, in-session confirmation, 55/57 calls, 0 failed) / COMPLETED** (target clarified: reconstructed seed-42 elite `direct/concise/self_check/0.24`, k=3 × T18, cache OFF; **R = 0.9358**, raw `[0.5, 0.5556, 0.5556]`, mean 0.5370, SD 0.0321, per-task consistency 0.9444; artifact `results/final/e13_robustness/result.json`); **E14 EXECUTED (§20, 2026-09-29, in-session confirmation, 240/495 calls, 0 failed) / COMPLETED** (5 fresh arms: control + 4 frozen-gene, T6, gens 4, seed 42, frozen values = E1 seed-42 selected config `direct/concise/self_check/0.24`, stale ≈248 estimate flagged; best 0.8333 all arms, final-gen mean 0.8333/0.7917/0.7500/0.5833/0.7083 for control/planning/reasoning/verification/temperature, descriptive only; artifacts `results/final/e14_ablation/*/result.json`); **E12 EXECUTED (analysis-only, 2026-09-29, 0 new calls) / COMPLETED** (`results/final/e12_efficiency/result.json` — latency/tokens/wall-clock over the completed E0–E14 artifacts); **E15 EXECUTED (§21, 2026-09-29, in-session confirmation, 84/243 calls, 0 failed) / COMPLETED** (T6, pop 4, gens 10, seed 42; 157 cache hits / 84 misses; best 0.8333, final-gen best 0.8333, final-gen mean 0.6667, mean over generations 0.7417, diversity 1.0→0.75, lineage 40 records {initial 4, elitism 9, mutation 27}; artifact `results/final/e15_ten_gen/result.json`, descriptive only, single seed 42); E16 UNPERFORMED / PLANNED (BLOCKED) |

**Engineering items A1–A14 status (after Phase D, 2026-09-22):** **A1–A14 all IMPLEMENTED + TESTED, EMPIRICALLY UNVERIFIED** (no live LLM during Phase D). **Labels (corrected):** A4 = diversity recording/preservation; A5 = lineage. D1: A3, A4, A5. D2: A1, A6. D3: A8/A9/A10/A11. D4: A2/A12/A13. D5: **A7** (robustness R=max(0,1−2·SD(f_i)), k=3, per-task consistency; `src/evoagent/experiments/robustness.py` + 17 offline tests) and **A14** (10+ generation structural readiness with MockExecutor; 33 offline tests; planned T6/pop4/gens10 guardrail 243 verified by arithmetic only). Safe suite **514 passed, 4 warnings**. Diversity **preservation** (immigrants) remains NOT IMPLEMENTED under A4 and is not on the A1–A14 critical path. Tool usage remains NOT EVALUABLE (no tools in genome/prompts/executor).

**D5 honesty constraints (explicit):**
- **E13 robustness EXECUTED once (2026-09-29, §19, 55/57 calls, 0 failed):** a single fixed target genome, k=3 × T18, cache OFF — `R = 0.9358` (descriptive, k=3, no significance); no further robustness run exists without a fresh sheet.
- **A 10-generation real-LLM experiment has now been executed** (E15 EXECUTED / COMPLETED, §21, 2026-09-29, in-session confirmation, 84/243 calls, 0 failed; artifact `results/final/e15_ten_gen/result.json`; A14 empirically exercised).
- **D5 is engineering-complete only** — A7 and A14 are IMPLEMENTED + TESTED + EMPIRICALLY UNVERIFIED.

**B0 / E0 execution (2026-09-22):** User explicitly authorized the exact E0 sheet in-session (local Ollama only, `http://localhost:11434/v1`, `qwen2.5:1.5b`, T6, pop 2, gens 1, seed 42, independent/0.2, crossover off, diversity recording on, diversity preservation off, lineage on, elite 1, max 20 calls, timeout 60s, retries 2, cache ON at `results/final/e0_calibration/e0_cache.json`, output `results/final/e0_calibration/`, cloud/paid FORBIDDEN). External classifier: NOT PRESENT. Driver: `scripts/run_e0_calibration.py` (loopback guard + probe + `ExperimentRunner` + `validate_execution_stats`).

**E0 measured facts (instrumentation calibration only — not a research conclusion):**
- `status=COMPLETED`; `authorization.granted=true`; `executor=LLMExecutor`; endpoint loopback; no cloud/paid fallback used.
- Calls: **12 successful / 0 failed**; budget **12/20** (not exhausted); retries 0; cache **1 hit / 12 miss**.
- Diversity recorded: `1.0` (n=2). Lineage recorded: 2 records (origins=`initial` only; gens=1 so no mutation/crossover offspring).
- Latency (A8, live): count 12, mean 3918 ms, median 2351 ms, p95 3812 ms, max 20076 ms; wall-clock ~47.05 s.
- Tokens (A9, live): **`available=true`** on Ollama `/v1` path — prompt 733, completion 79, total 812 (never estimated).
- Failure events: 0. Cost convention: `not_applicable_local_ollama` / `not_measured`.
- Fitness recorded: best=final=0.833333… — **calibration artifact only; no improvement claim.**
- Protected artifacts unchanged (pilot md5 `1f38298cf8df6cff30e05f882606937f`).
- Safe suite after run: **514 passed, 4 warnings**.

**Empirical coverage from E0 (narrow):** A4 diversity recording, A5 lineage (initial only), A8 latency, A9 tokens, A10 cost convention — **exercised on live path**. A1–A3 mutation/crossover **configured but not exercised** (gens=1 produces no offspring). A2 LLM-guided mutation not used. A6/A7/A12–A14 **not exercised by E0**. A11 remains NOT EVALUABLE. Diversity **preservation** still NOT IMPLEMENTED.

**Honesty constraints after E0:** No multi-generation fitness trajectory; no baseline comparison; no ablation; no robustness R; no 10-gen run; no research conclusion. Next batches B1–B6 each need a **fresh** per-session authorization sheet. `"continue"` is not approval.

**B1 / E1 preparation (2026-09-22, safe preflight only — NOT executed):**
- Preflight checks 1–20 all PASS (GET-only probes + arithmetic); `qwen2.5:1.5b` present; T18 verified (18 tasks, 6 categories, ids instr/reas/struct/ver/plan/code `_001-003`); `ExperimentConfig` accepts full E1 params; MockExecutor rejected; loopback guard verified; no cloud env keys; E1 output dir absent.
- **Issue 1 RESOLVED — Option A (shared-baseline orchestration):** single `run_research_experiment` invocation (`runs=3`, seeds 42/43/44), **baseline evaluated once after all runs** (shared control, E3 billed once inside E1), **probe once before runs**, **per-seed cache isolation + shared-baseline cache** (final policy, 2026-09-22 cache-key audit): files `results/final/e1_research/e1_cache_seed_{42,43,44}.json` + `e1_cache_baseline.json`, derived from template `e1_cache.json` by `run_research_experiment` via `LLMExecutor.set_cache_path` rotation — cross-seed reuse is impossible by file separation because the cache key does not contain the seed (key space per task: 8 strategy combos × 101 quantized temperatures = 808; distinct seeds CAN produce identical keys). Guardrail auto-build fixed: `baseline_evaluations=1` (was incorrectly `cfg.runs`) → `build_research_llm_guardrails(18,4,3,runs=3,baseline_evaluations=1)` → **max_calls=669** ceiling (= 3·4·18·3 + 18 + probe 1 + headroom 2). Expected provider calls: **~559** (1 probe + 540 unique evolution with within-seed elite cache + 18 baseline). Option B (independent per-seed runs, baseline×3, ceiling 711, expected 597) rejected: contradicts E3 shared-control and matrix ~559 figure.
- **Issue 2 RESOLVED — Generations = 3:** `docs/experiment.md` matrix E1 row corrected **Gens 4 → 3** (Phase B design, authorization sheet, and WORKLOG all specify gens 3; the matrix `~705 total` figure was computed at G=3 — G=4 would be 921, proving the Gens column was the typo). Corrected matrix E1: T18 / pop 4 / **gens 3** / seeds 42,43,44 / **~669 total / ~559 provider**.
- Guardrail arithmetic: `build_research_llm_guardrails(18,4,3,runs=3,baseline_evaluations=1)` → **max_calls=669** (enforced ceiling). `baseline_evaluations=3` (legacy, no longer used by auto-build) → 705. Per-seed (runs=1,baseline=1) → 237; no-baseline `build_llm_guardrails(18,4,3)` → 219. Sheet reports **Maximum calls = 669**.
- Safe suite re-confirmed: **514 passed, 4 warnings**. Protected artifact md5s unchanged. Git: HEAD `6ef5eb0`, 37 dirty, nothing staged.
- **E1 PREPARED / UNPERFORMED (historical prep state).** Superseded by the partial-execution entry below.

**E1 previous attempt (2026-09-22) — PARTIALLY EXECUTED / ABANDONED AS PRIMARY RESEARCH EVIDENCE:**
- Authorized in-session and began execution (local Ollama, exact sheet: T18, pop 4, gens 3, seeds 42/43/44, independent/0.2, crossover false, diversity recording on / preservation off, lineage on, elite 1, timeout 60s, retries 2, cache ON per-seed isolation, **max calls 669**, baseline once, cloud/paid FORBIDDEN).
- **295 successful provider responses** preserved: `e1_cache_seed_42.json`=144, `e1_cache_seed_43.json`=126, `e1_cache_seed_44.json`=25. Seeds **42** and **43** completed evolution **in memory** (metrics lost with the process). Seed **44 stopped** during execution (gen0 incomplete). **Baseline never ran.** **`result.json` never existed.**
- Failure count, retry count, and exact prior `budget_used_calls`: **UNKNOWN / unrecoverable** (execution log lost). Prior process **manually stopped**. Ollama currently **down**.
- **Not a completed E1 result; not resumable under the old budget; caches not reused for any future run.** Evidence: originals left unmodified under `results/final/e1_research/`; byte-identical copies + label at **`results/final/e1_partial_2026-09-22/`** (PARTIALLY EXECUTED — INCIDENT EVIDENCE — NOT A COMPLETED RESEARCH RESULT). **RQ-1 remains INCOMPLETE.**

**Fresh E1 — PREPARING (2026-09-23, no LLM this session):**
- Clean output path **`results/final/e1_research_fresh/`** (empty); fresh caches `e1_cache_seed_{42,43,44}.json` + `e1_cache_baseline.json` under that path only — **no partial cache copied in**. Driver `scripts/run_e1_research.py` retargeted with refusal guards. Research design **unchanged** from the original authorized sheet.
- Guardrail re-verified from live source: `build_research_llm_guardrails(18,4,3,runs=3,baseline_evaluations=1)` → **669** (3×4×18×3+18+1+2). Preflight offline checks PASS; Ollama DOWN (not restarted); safe suite **518 passed, 4 warnings**; protected md5s unchanged. Fresh E1 awaits a new per-session authorization sheet (`docs/authorization.md` §10); **not executed**. **Zero LLM calls / zero generation / zero pulls / zero cloud / zero commit-push this session.**

**Fresh E1 AUTHORIZED_RUN_FAILED (2026-09-23) + recovery PREPARED / NOT EXECUTED:**
- Authorized fresh E1 ran under the exact sheet (local Ollama, `qwen2.5:1.5b`, T18, pop 4, gens 3, seeds 42/43/44, independent/0.2, crossover false, diversity recording on / preservation off, lineage on, elite 1, timeout 60s, retries 2, cache ON per-seed isolation, **max calls 669**, baseline once, cloud/paid FORBIDDEN).
- **Verified facts:** all three seeds completed evolution in process: cache entries **144 + 126 + 126 = 396** (unique keys, no empty values); Ollama journal **398× HTTP 200 + 1× HTTP 500 at 12:27:52**; `validate_execution_stats` rejected with **1 failed provider call**; **baseline never ran**; **no `result.json`**; in-process budget/failure/retry stats lost with the process; budget **not** exhausted.
- **Accounting (provenance-labeled, conservative):** successful=396 **PROVEN** (successes-only caches); failed lower bound=1 **PROVEN** (journal HTTP 500 is retryable → budget charged); failed point estimate=1, budget_used=397, remaining=272 **RECONSTRUCTED** (in-process counters lost); conservative bound **budget_used_upper=399 / reserve=2 / remaining_lower=270 RECONSTRUCTED** (one charge reserved per unexplained HTTP 200); retries **UNKNOWN**; whether the HTTP 500 was followed by a successful retry for the same logical call **UNKNOWN**. **Correction (source audit):** the 398−396=2 HTTP-200 delta is **NOT** explained by GET/HEAD health checks — EvoAgent issues only `POST /v1/chat/completions` (`llm/client.py`) and `ensure_loopback_provider` does no network I/O; the origin of those 2 responses is **UNKNOWN**, and they are covered by the accounting reserve rather than assumed free.
- **Recovery mechanism (engineering only, not executed):** `src/evoagent/experiments/e1_recovery.py` (manifest + fail-closed budget checks + combined stats); `LLMExecutor.seed_prior_usage()` (pre-charge without resetting budget; this-run failures still rejected by validation; historical failures preserved separately); `scripts/prepare_e1_recovery.py` (offline, wrote `e1_recovery_manifest.json`); `scripts/run_e1_recovery.py` (hard gate `RECOVERY_AUTHORIZATION_GRANTED=False`, verified refusal). Planned conservative recovery calls=24 (baseline 18 + probe 1 + evolution allowance 3 + retry headroom 2) ≤ **conservative** remaining 270 (point estimate 272).
- **Offline tests:** `tests/experiments/test_e1_recovery.py`. Safe suite **540 passed, 4 warnings**. Protected md5s + E1 cache md5s unchanged. **Zero** LLM/Ollama generation / model pulls / cloud / commit-push this session.
- **Recovery refinement (2026-09-27, engineering only — still NOT EXECUTED):**
  - **Conservative accounting rule:** recovery now pre-charges `prior + accounting_reserve` (397 + 2 = **399**) so the 669 ceiling holds under worst-case prior usage; safety is checked against `budget_used_upper_bound` / `budget_remaining_lower_bound` (**270**), never the favorable point estimate; a manifest built without the journal HTTP-200 count yields an UNKNOWN conservative bound and **fails closed**.
  - **Provenance correction:** `failed_calls=1`, `budget_used=397`, `remaining=272` are **RECONSTRUCTED** (in-process counters lost), not PROVEN; `successful=396` and the failed **lower bound=1** (journal HTTP 500, retryable → charged) are PROVEN.
  - **Step 6 verified offline:** replaying the study with the preserved per-seed caches reproduces initial population, generation results, fitness progression, diversity, lineage and baseline scores **byte-for-byte with zero provider calls** (`test_replay_reconstructs_evolution_with_only_baseline_calls`); historical **latency/tokens are NOT reconstructable** and are reported only for the recovery run.
  - **Step 8 verified:** baseline is the only real provider work remaining — exactly **18** calls (18 task evaluations, no probe/guardrail inside the baseline path; probe and evolution are cache hits) → planned 24 ≤ conservative remaining 270.
  - Manifest regenerated offline (schema upgrade; **cache files untouched**, md5s unchanged); recovery driver gate re-verified refusal (exit 1).
- **RQ-1 was INCOMPLETE at this point (recovery PREPARED / NOT EXECUTED).** Recovery execution required a **fresh explicit recovery authorization** in the executing session; the original 669-call budget was never reset; `"continue"` is not approval. Superseded by the E1 RECOVERY EXECUTED entry below.

**E1 RECOVERY EXECUTED (2026-09-27) — `COMPLETED_VIA_RECOVERY`:**
- **Authorization:** explicit in-session recovery authorization issued verbatim against the `docs/authorization.md` §10 recovery sheet (local Ollama only, `qwen2.5:1.5b`, T18, pop 4, gens 3, seeds 42/43/44, independent/0.2, crossover off, diversity recording on / preservation off, lineage on, elite 1, timeout 60 s, retries 2, cache ON, per-seed isolation, baseline shared once, max budget **669**, cloud/paid FORBIDDEN). Driver `scripts/run_e1_recovery.py` gate set to `RECOVERY_AUTHORIZATION_GRANTED = True`.
- **Preflight (before any provider call):** seed cache md5s matched expectations; `e1_cache_baseline.json` / `result.json` absent; Ollama reachable with `qwen2.5:1.5b`; manifest validated (`AUTHORIZED_RUN_FAILED`, pending `['baseline']`, completed `[42,43,44]`, retries `UNKNOWN`, guardrail 669, planned 24 ≤ conservative 270); `assert_recovery_within_budget` OK; no cloud/paid env keys.
- **Integrity during run:** the three preserved seed caches were made read-only (`chmod 444`) with md5 snapshotted immediately before the run and re-verified immediately after; on any deviation the run fails closed before writing `result.json`; file modes restored in `finally`. **Post-run: md5s unchanged** (`seed_42 7eba3590ec76d1403ac512ef30ad5866`, `seed_43 e0350e165f8bb2909f2ea89909bd4616`, `seed_44 f3862dc01ba6d0cda9c85e4d0faff5f7`), mtimes unchanged (2026-09-23), modes restored to 644.
- **Replay verified in-process:** `cache_hits = 649` (1 probe + 648 evolution evaluations = 3×4×18×3 + probe), **`cache_misses = 18` (baseline only)** — enforced by two driver assertions (`misses == 18`, `hits >= 396`) that fail closed if replay was not cache-only.
- **Call accounting (final):** new provider work = **18** (baseline only, exactly the planned minimum). Combined view: **successful = 414** (396 historical + 18 recovery), **failed = 1** (historical HTTP 500 only; `recovery_run_failed_calls = 0`), `budget_used_calls = 417 / 669` (conservative pre-charge **399** + 18), `budget_remaining = 252`, `budget_exhausted = false`. Budget **never reset**.
- **Result artifact:** `results/final/e1_research_fresh/result.json` — `status = COMPLETED_VIA_RECOVERY`, experiment E1 / batch B1, `recovery.recovery_status = EXECUTED` (manifest's pre-run `PREPARED_NOT_EXECUTED` preserved as `manifest_status_at_execution_start`; the manifest file itself is an unchanged point-in-time record), seeds `[42,43,44]`, baseline cache **18 entries**.
- **Stats views kept distinct:** `llm_execution` = combined historical+recovery (deliberately keeps the 1 historical failure); `llm_execution_recovery_run` = this-run counters only (`failed_calls = 0`), which is the object `validate_execution_stats` is applied to; `llm_execution_pre_baseline` = pre-baseline snapshot; `llm_execution_validation` documents which view was validated and why the combined view must not be re-validated as a fresh run.
- **Honesty labels retained:** `retries = UNKNOWN_NOT_FABRICATED` for the historical attempt (recovery-run retries measured = 0); historical HTTP 500 (status 500, `2026-09-23T12:27:52+05:30`) preserved in `metadata.recovery_integrity`; `historical_partial_attempt_is_completed_result = false`; latency/tokens reported **only for the recovery run** (18 calls) because historical latency is not reconstructable.
- **Observed measurements (descriptive only, no improvement claim):** baseline mean **0.6111**, initial population mean **0.5556**, evolved population mean **0.5069** over 3 seeds — i.e. the evolved population scored **below** the manual baseline and below initialization. Recorded as measured; no tuning, re-run, or post-hoc claim follows from it.
- **Verification after the run:** seed cache md5s unchanged; protected artifact md5s unchanged (review1 `93063039…`, review1_tasks `b0bf8ed6…`, diagnostic `00e0e295…`, research `e65cc073…`, pilot `1f38298c…`, E0 `ab26a63a…`); safe suite **541 passed, 4 warnings** (adds `test_executed_recovery_artifact_is_consistent`, which re-validates the artifact's budget/failure/provenance invariants, and updates the protected-artifact test now that the baseline cache legitimately exists with 18 entries). No commit/push performed.
- **Status after recovery:** E1 **EXECUTION COMPLETE** (`COMPLETED_VIA_RECOVERY`) with a valid `result.json`. **RQ-1 / P8-RQ1 evidence now exists** (baseline vs initial vs evolved over 3 seeds); the formal analysis and any RQ-1 conclusion remain **pending B4 / E12** and must state the no-improvement observation above rather than a positive claim. E2/E4 were prepared then executed (below: E2 COMPLETED, E4 AUTHORIZED_RUN_FAILED — no result.json, pending fresh authorization); E5–E16 remain UNPERFORMED / PLANNED, each needing its own fresh per-session authorization.

**Batch B2 — E2 + E4 PREPARED (2026-09-27, engineering + preflight only, zero LLM calls), then EXECUTED with in-session authorization:**
- **Scope label:** this authorization batch is labeled **B2** (E2 static baseline + E4 random search) as instructed. The master matrix still lists E2/E4 under B1 and B2 = E5–E8; that was **not** silently rewritten — see `docs/authorization.md` §11.
- **E2 (static baseline / BASE-1):** model `qwen2.5:1.5b`, local Ollama `http://localhost:11434/v1`, T18, **1** static evaluation, generations 1, seed 42, fixed genome planning=`direct` / reasoning=`concise` / verification=`none` / temperature=`0.0`, no mutation, no crossover, no diversity preservation, timeout 60 s, retries 2, cache ON at `results/final/e2_static/e2_cache.json`, output `results/final/e2_static/`, **maximum 21** calls (expected 19), **PREPARED / UNPERFORMED**.
- **E4 (random search):** same model/endpoint/T18/telemetry/budget semantics as E1, **K = 12** sampled genomes (population 12 × generations 1), seed 42, temperature sampling 0.0–1.0, **no selection, no mutation, no crossover**, timeout 60 s, retries 2, cache ON at `results/final/e4_random_search/e4_cache.json` (separate from E2 and from E1), output `results/final/e4_random_search/`, **maximum 219** calls (expected 216–217), **PREPARED / UNPERFORMED**.
- **Guardrails recomputed from source (not old estimates):** `build_llm_guardrails(18,1,1,…)` → **21**; `build_llm_guardrails(18,12,1,…)` → **219**; **combined B2 authorization maximum = 240**. Same builder/headroom rules E1 used (probe 1 + retry headroom 2).
- **New code:** `src/evoagent/experiments/b2_baselines.py` (guardrail builders, static-genome contract, shared evaluation path, crash-safe runners) and `src/evoagent/experiments/random_search.py` extended (additive: `evaluations` on the result + optional `on_evaluated` progress hook for honest partial records). Drivers `scripts/run_e2_static.py` and `scripts/run_e4_random_search.py` both hard-gated `B2_AUTHORIZATION_GRANTED = False` (verified: exit 1, **no output dir, no config, no LLM call**).
- **Crash-safety contract (all verified offline):** config persisted atomically **before** any provider call; `state.json` updated per phase; `result.json` written **only after** `validate_execution_stats` passes; failure path writes `failure.json` with `status=INCOMPLETE_NOT_COMPLETED`, the phase, the **actual** in-process counters and partial progress, and **never** writes `result.json`; existing `result.json` is never overwritten; caches/outputs isolated with E1 cache names and E1/E0 output directories refused; actual call counters preserved everywhere.
- **Preflight (GET-only + offline), 12/12 PASS:** Ollama reachable (`GET /api/tags`), `qwen2.5:1.5b` present, T18 = 18 tasks / 6 categories, E2 static genome valid, E4 K=12 (MockExecutor), `LLMExecutor` selected with 21/219/240 guardrails, loopback guard accepts localhost and rejects non-loopback, no cloud env keys, sheets mark cloud/paid FORBIDDEN, output paths isolated and absent, 10 protected artifacts md5-verified unchanged, E1 `result.json` untouched. **No generation performed.**
- **Validity:** E2/E4 never compared with historical mock data; report fields fixed per experiment (E4: best/mean fitness, per-category, latency, tokens, failures, retries, cache stats, actual calls; E2: fitness, per-category, latency, tokens, calls, failures/retries, configuration); **no RQ-1 claim from this batch**.
- **Tests:** `tests/experiments/test_b2_baselines.py` (20 tests: guardrails-from-source, genome contract, K=12, T18, both happy paths under a stub executor, overwrite refusal, probe-failure and mid-run-failure honesty, E4 partial record, isolation guards, driver gates closed and side-effect free, E1 artifacts unchanged). Safe suite `python3 -m pytest -q --ignore=tests/repo/test_evaluation.py` → **561 passed, 4 warnings**. **Zero LLM calls / zero generation / zero model pulls / zero cloud / zero commit-push.**
- **STOP:** B2 is **PREPARED / NOT EXECUTED.** Execution requires in-session confirmation of both exact strings in `docs/authorization.md` §11 and flipping both gates. `"continue"` is not approval.

**Batch B2 execution outcome (2026-09-27, same session, both confirmation strings received):**
- **Authorization verification:** E4's string matched byte-for-byte; E2's matched **779/780 characters** — only the terminal period was dropped at the paste join between the two strings, with no parameter, budget, path or prohibition differing. Both drivers now carry `B2_AUTHORIZATION_GRANTED = True` plus the verbatim received string and `confirmation_verification`, stored inside each artifact's `authorization` block.
- **E2 COMPLETED:** `results/final/e2_static/result.json` — status `COMPLETED`, fitness **0.6111**, 6 categories (code_reasoning 0.6667, instruction_following 1.0, planning 0.6667, reasoning 0.6667, structured_output 0.0, verification 0.6667), **19 ok / 0 failed**, budget **19/21**, retries 0, cache 0 hits / 19 misses, latency n=19, tokens available, `failure_events = []`, `validate_execution_stats` PASS, `state.json` = `completed`, no `failure.json`, config persisted pre-run and never rewritten (its `status` field is the point-in-time pre-execution record — the outcome lives in `result.json`/`state.json`). Fitness is **numerically identical to E1's shared baseline mean (0.6111)** despite fresh calls: same static genome at temperature 0.0 with deterministic provider responses; recorded as an observation only.
- **E4 AUTHORIZED_RUN_FAILED:** one non-retryable provider `TimeoutError` (`error_class=TimeoutError`, `category=non_retryable`, `retryable=false`) → **215 ok / 1 failed**, budget **216/219** (not exhausted), retries 0, cache 215 entries + 1 hit, latency n=216. Crash safety held exactly as designed: **no `result.json`**; `failure.json` records `status=INCOMPLETE_NOT_COMPLETED`, `phase=validation`, the real counters, and partial progress (12/12 genomes attempted, fitness scores recorded but **not reported as results** because one evaluation contains a failed call); `state.json` = `failed`. **Retry note:** the authorized `retries: 2` did not apply because `is_retryable()` (`src/evoagent/llm/retry.py`) returns `False` for a raw `TimeoutError` (not an `LLMError`, not a `URLError`) — changing that classification would alter authorized run semantics and needs its own authorization.
- **Combined batch usage: 19 + 216 = 235 of the 240 ceiling** (E2 19/21, E4 216/219; remaining 2 + 3 = 5).
- **Verification after execution:** all 11 protected artifacts byte-identical (E1 seed caches + E1 baseline + E1 `result.json` + review1 + review1_tasks + diagnostic + research + pilot + E0); safe suite **564 passed, 4 warnings** (gate tests now assert the authorized sheet without ever invoking `main()`; new post-execution tests validate E2's completed artifact, E4's honest failure artifact, and the ≤240 combined ceiling); nothing staged or committed.
- **STOP for any further E4 work:** resuming the single missing cache key inside the remaining 3-call allowance, changing the timeout, or re-classifying the timeout as retryable all require a **fresh explicit authorization in the executing session**. The 219-call and 240-call ceilings are never reset, and no further generation runs without it. `"continue"` is not approval.
- **E4 resume (§12) EXECUTED — E4 COMPLETED.** Confirmation typed in-session matched
  **exactly (1116/1116 chars** after stripping trailing whitespace**)**, gate
  `E4_RESUME_AUTHORIZATION_GRANTED = True`, then `python3 scripts/run_e4_random_search.py`
  completed. Mechanics (offline-tested first): `PriorAttempt` read from `failure.json`
  with fail-closed validation, prior usage pre-charged via `seed_prior_usage` so the
  219 ceiling is never reset, `config.json`/`failure.json` preserved **byte-for-byte**
  (md5-identical), `resume.json` written instead, combined view keeps
  `failed_calls = 1` visible while `llm_execution_resume_run` is the validated view,
  attempt-1 latency/tokens never merged.
- **E4 result:** `results/final/e4_random_search/result.json` — `COMPLETED`, best
  **0.6111**, mean **0.5239** over 12 genomes; per-category code_reasoning 0.5833,
  instruction_following 0.9491, planning 0.4444, reasoning 0.5833, structured_output
  0.0, verification 0.5833. Combined stats: 216 ok / **1 historical failed**,
  budget **217/219** (216 pre-charged + 1 new call), retries 0, cache 217/217,
  invariant `budget_used == successful + failed` holds; resume-run view: 0 failed,
  `validate_execution_stats` PASS while the combined view is rejected by the same
  validator (by design). Attempt-1 latency n=216 preserved in `prior_attempt`.
- **Final batch B2 usage: E2 19/21 + E4 217/219 = 236 of 240.** Verification after
  the resume: protected artifacts **12/12 md5-identical** (adds E2 `result.json` to
  the earlier 11), attempt-1 `config.json` + `failure.json` byte-identical, cache grew
  215 → 216 entries (= combined successful calls), safe suite **572 passed, 4
  warnings**, nothing staged or committed. Descriptive scores only — **no RQ-1 claim
  from B2**; E5–E11 ran under batch **B3A** (§14, Group A only) —
  **8/9 COMPLETED, `e11_pop_6` INCOMPLETE** — with Group B reuse arms and
  E8 never executed outside that sheet, E13 is **EXECUTED / COMPLETED**
  (§19, 2026-09-29, R = 0.9358), E14 is **EXECUTED (§20, 2026-09-29,
  240/495 calls, 0 failed) / COMPLETED** (5/5 arms, descriptive only), and
  E15 is EXECUTED / COMPLETED (§21, 2026-09-29, in-session confirmation,
  84/243 calls, 0 failed; gate closed again after the run) and E16
  UNPERFORMED / PLANNED (BLOCKED, needing its own fresh
  per-session authorization; E12 is analysis-only and required no
  authorization sheet; it is EXECUTED / COMPLETED —
  `results/final/e12_efficiency/result.json`, 2026-09-29, 0 new calls).
  `"continue"` is not approval.

**Not applicable / out of scope:** co-evolution (not in original plan); tool usage evaluation (no tool layer exists); monetary cost ($ — local Ollama, cost not measured); significance testing (single-seed descriptive claims only per validity rules).

**Batch B3 — E5–E11 PREPARED (2026-09-28, engineering + GET-only preflight only, zero LLM calls): NOT AUTHORIZED / NOT EXECUTED.**
- **Scope label:** the instruction that prepared this batch calls the combined
  E5–E11 batch **B3**; the matrix's earlier draft labels (B2 = E5–E8,
  B3 = E9–E11) were **not** silently rewritten — both are recorded in
  `docs/authorization.md` §13.
- **Inventory:** 16 arms total — **9 executable** (each with its own output dir and
  isolated cache), **6 reuse** (0 new calls, exact `control_fingerprint` match
  required against a COMPLETED, 0-failed-calls source `result.json`), **1 blocked**
  (`e8_arm_b`: no authorization sheet covers E8, so the arm fails closed instead of
  running the OFF configuration twice; the immigrant-injection mechanism it needs
  was later implemented and tested offline on 2026-09-28 — see the E8 entry below).
- **Budget:** combined enforced ceiling **685** provider calls, expected **513**,
  reuse-contingency worst case **1060** (NOT covered by §13). E6's LLM-guided
  mutation adds **9** real calls charged to the same run budget (mutation cache OFF),
  recorded separately. Cloud and paid fallback remain FORBIDDEN.
- **Code:** `src/evoagent/experiments/b3_batch.py` (arm inventory, guardrails,
  expected-call arithmetic, sheets, control fingerprints, isolation checks,
  crash-safe `run_b3_arm`), `scripts/run_b3_arm.py` (gate
  `B3_AUTHORIZATION_GRANTED = False`), `scripts/preflight_b3.py` (GET-only),
  an additive `on_generation` callback hook in `EvolutionEngine.run`
  (behavior unchanged when unused), `tests/experiments/test_b3_batch.py` (36 tests).
- **Verification:** safe suite **608 passed, 4 warnings**; protected artifacts
  **24/24 md5-identical**; preflight **10 PASS / 2 FAIL / 2 INFO** — Ollama is
  **not reachable** at `http://localhost:11434` (connection refused) and
  `qwen2.5:1.5b` could not be checked, reported honestly rather than papered over;
  zero generation performed.
- **STOP:** B3 is prepared and **not executed**; no B3 output directory exists.
  Execution requires typing the exact §13 string in the executing session and
  flipping `B3_AUTHORIZATION_GRANTED`. `"continue"` is not approval.

**Batch B3A — execution-safety correction (2026-09-28): AUTHORIZED + EXECUTED — 8/9 COMPLETED, `e11_pop_6` INCOMPLETE, 387/685 calls.**
- **Blocker 1 — the 685 vs 1060 ambiguity.** Inspected every reuse arm
  against the artifacts on disk: **all six controls are MISSING** (they live
  under `results/final/e5_mutation_arms/…`, which does not exist because B3
  never ran). Verified statuses via `b3_batch.reuse_status`: `e7_arm_a`,
  `e8_arm_a`, `e9_rate_0_0`, `e9_rate_0_2`, `e10_elite_1`, `e11_pop_4` →
  **MISSING** (0 REUSABLE, 0 INVALID, 0 NOT COMPLETED).
- **Split decision:** **Group A = 9 executable arms** (E5 ×2, E6, E7 arm B,
  E9 rate 0.4, E10 elite 0/2, E11 pop 2/6) — ceiling **685**,
  expected **513**, recomputed from current source as the sum of those nine
  per-arm guardrails, i.e. the worst case of everything B3A can authorize.
  **Group B = the 5 non-E8 reuse arms** — not authorized here (0 calls after
  a completed control matches an exact fingerprint, else up to 375 fresh;
  cumulative 1060 belongs to a future sheet, never to B3A). **E8 excluded.**
- **Blocker 2 — E8 stays hidden-in-plain-sight impossible:** `e8_arm_b`
  remains **BLOCKED** — as of the B3A session the engineering prerequisite was
  **missing** (no immigrant path in `EvolutionEngine`, no preservation fields in
  `ExperimentConfig`, recorded as such in the 2026-09-28 WORKLOG entry);
  `e8_arm_a` leaves the batch with E8. No OFF-vs-OFF, no duplicate control,
  no fabricated immigrants; E8 stays in the research plan as unperformed and
  RQ-S4 / EXP-D stay unanswered. **Prerequisite met later the same day (2026-09-28):
  preservation is now IMPLEMENTED + TESTED but EMPIRICALLY UNVERIFIED** (see the
  E8 engineering entry in `WORKLOG.md`) — `e8_arm_b` still fails closed because
  no authorization sheet covers E8, so the arm is **not** unblocked and E8 is
  **not** marked complete.
- **Code:** `b3_batch.B3A_GROUP_{A,B}_ARM_IDS`, `B3A_EXCLUDED_ARM_IDS`,
  `arm_group()`, `B3A_MAX_CALLS` (685), `B3A_EXPECTED_CALLS` (513),
  `B3A_GROUP_B_FRESH_MAX_CALLS` (375), `B3A_CONTINGENCY_MAX_CALLS` (1060),
  `b3a_ceiling()`, `reuse_status()`, `B3A_CONFIRMATION`; driver
  `scripts/run_b3_arm.py` now gates on `B3A_AUTHORIZATION_GRANTED = False`
  and refuses Group B / E8 with exit 2; `scripts/preflight_b3.py` reports the
  split (new check 13: partition exhaustive + disjoint + self-covering).
- **Verification:** safe suite (below); protected artifacts 24/24 md5-identical;
  preflight 11 PASS / 3 FAIL / 7 INFO (Ollama down, model unchecked, §14
  pending at that moment); **no B3/B3A output directory exists**; zero LLM
  generation, zero model pulls, zero cloud/paid, zero commit/push.
- **Execution (2026-09-28, same session as the split):** user typed the
  exact §14 string (sha256 `7cc245cc…` byte-identical), gate opened, 9 arms
  attempted → **8 COMPLETED** (`e5_arm_a` 24/75 [started via the test
  harness's driver invocation while the gate was open — full authorized
  path, disclosed in §14.5a], `e5_arm_b` 42/75, `e6_llm_guided` 51/85,
  `e7_arm_b` 42/75, `e9_rate_0_4` 54/75, `e10_elite_0` 42/75,
  `e10_elite_2` 36/75, `e11_pop_2` 24/39), **`e11_pop_6` INCOMPLETE**
  (72/111: all 3 generations ran, 1 non-retryable 60 s timeout failed
  validation → `failure.json`, no `result.json`; resume/re-run needs a
  **new** authorization, ceiling never resets). **387/685 total.**
  Controls now COMPLETED → all 6 reuse arms **REUSABLE** (still Group B,
  still UNPERFORMED). Gate **restored to False**, confirmation cleared;
  preflight 14 PASS / 0 FAIL; suite 617 passed; 24/24 protected md5s.
- **STOP:** the authorized B3A session is over and the gate is closed
  again. `e11_pop_6`, Group B and E8 need their own new sheets.
  `"continue"` is not approval.
- **`e11_pop_6` recovery audit (2026-09-28, later session — offline,
  zero provider calls):** exact accounting proven by evidence +
  deterministic cache replay: 71 ok / 1 non-retryable `TimeoutError` /
  0 retries / 72-of-111 used; the single missing evaluation is
  **generation 2 (final), `agent_002`, `struct_001`**, key
  `222e492b…de75`, and the replay reproduces `failure.json`'s
  progression bit-exactly (108 lookups, 107 hits, 1 miss, probe cached).
  Recovery is **PREPARED / NOT EXECUTED** under `docs/authorization.md`
  §15: `e11_pop6_recovery.py` (fail-closed: replay must match, exactly
  one miss, miss must be in the final generation, planned 3 ≤ 39
  remaining, seeded 71/1/72 never reset, expected success total
  73/111, `failure.json`/`config.json`/71 cache entries never rewritten,
  failed recovery → `recovery_failure.json` only) + gated
  `scripts/run_e11_pop6_recovery.py` (closed; exit 3 under pytest) +
  read-only `scripts/audit_e11_pop6.py`. Suite **635 passed**;
  attempt-1 artifacts md5-identical; preflight 14 PASS / 0 FAIL.
  **Incident fix:** `run_b3_arm.py` (and the recovery driver) now refuse
  with exit 3 whenever `PYTEST_CURRENT_TEST` is set — root cause of the
  `e5_arm_a` harness execution (gate open + driver test) documented in
  WORKLOG.
- **e11_pop_6 recovery EXECUTED (2026-09-28, §15, in-session
  confirmation byte-identical sha256 `d6ae0bf7…`):**
  `python3 scripts/run_e11_pop6_recovery.py` → **exit 0,
  `COMPLETED_VIA_RECOVERY`** — exactly **1 new provider call** (0
  failed, 0 retries), this-run cache 108 hits / 1 miss, combined
  **73/111** (72 attempt-1 + 1 recovery; historical failed call 1 kept
  separate; latency/tokens `attempt_2_only`, never merged with
  attempt-1's 72-sample aggregates). Attempt-1 `failure.json` /
  `config.json` byte-identical (`47a466aa…` / `8d22bc1b…`), cache
  71 → 72 entries additive only (`6209fb2d…`), `result.json`
  `2e205bfa…`. The recovered fenced-JSON response scores 0 under the
  unchanged `json_keys` evaluator (same as the historical failed
  evaluation), so gen2 aggregates equal attempt-1's recorded
  progression; best fitness 0.8333. Gate closed again afterwards;
  suite **635 passed**; preflight 14 PASS / 0 FAIL; protected 24/24;
  git untouched. Remaining B3 items need new sheets: Group B, E8
  (BLOCKED), B4.
- **Group B reuse readiness VERIFIED (2026-09-28, preparation only —
  zero provider calls, zero writes):** all five Group B arms
  (`e7_arm_a`, `e9_rate_0_0`, `e9_rate_0_2`, `e10_elite_1`,
  `e11_pop_4`) re-verified REUSABLE via `reuse_status` +
  `validate_reuse_artifact`: control `result.json` exists, status
  `COMPLETED`, 0 failed calls, budgets 24/75 and 42/75 not exhausted,
  exact **22-field `control_fingerprint`** match, full B3 schema +
  loader contract, sheet `maximum_calls` = **0**, reuse arms declare
  no output/cache (never write), analysis references the control
  in place via `reuse_source_result_path`. A formal sheet **is**
  required even at 0 calls (§14.3 "needs its own later authorization",
  driver exit 2, budget-bound fallback) → **`docs/authorization.md`
  §16**: the exact §16.4 string (2595 chars, sha256 `da08add0…d06081`)
  was then typed in-session, byte-identical, and the finalization was
  **EXECUTED read-only: 5/5 arms FINALIZED, 0 new provider calls, 0
  writes under `results/`** (`validate_reuse_artifact` re-run
  fail-closed → 5 pass / 0 refused; record in §16.5). For every B3
  study the control is available and the Group B arm is finalized
  (E5/E6/E7/E9/E10/E11). **E8 stays BLOCKED**; **B4 untouched**; no
  manifest or copy exists — reference in place by design; B3A
  accounting unchanged 388/685.

- **E8 DIVERSITY PRESERVATION ENGINEERING (2026-09-28, engineering + offline
  tests only — zero provider calls):** the Phase-B prerequisite for E8 is now
  **IMPLEMENTED + TESTED but EMPIRICALLY UNVERIFIED**. Added to
  `ExperimentConfig`/`ResearchExperimentConfig`: `diversity_preservation`
  (False), `diversity_threshold` (0.5), `immigrant_rate` (0.25), validated to
  [0,1]; `EvolutionEngine` gains the immigrant path (runs inside
  `_create_next_generation`, skipped for the discarded post-final generation;
  diversity = `compute_diversity()` of the newly created next generation,
  strict `<` threshold; `k = max(1, round(rate × pop))` clamped to non-elite
  slots; worst non-elite ranked by parent-fitness proxy with slot-index
  tie-break; elites never replaced; immigrants from a seed-derived
  `PopulationFactory` (`base_seed + 1_000_003 × (generation+1)`), lineage
  `origin="immigrant"`, no LLM calls); `GenerationResult` records
  `preservation_triggered` / `immigrant_count` / `diversity_before` /
  `diversity_after` (omitted when off); `elite_count == population` crash fixed.
  **E8 still BLOCKED:** `e8_arm_b` has no authorization sheet → fails closed,
  `maximum_calls` 0, budget still 75/60, arm excluded from B3A; the 22-field
  `control_fingerprint` is unchanged (preservation knobs are arm-level only).
  Tests: **42 new** (`test_diversity_preservation.py` 28,
  `test_e8_readiness.py` 14) → suite **677 passed, 4 warnings**; preflight
  **14 PASS / 0 FAIL**; protected 24/24; 53-file + §16 baselines byte-identical;
  git 0 staged / no commit / no push. Status label: **IMPLEMENTED + TESTED /
  EMPIRICALLY UNVERIFIED**; B4 untouched.

- **E8 §17 EXECUTED (2026-09-28, authorized fresh sheet, 96 provider calls):**
  control `e8_ctrl_off` vs treatment `e8_treat_on` (seed 42); both
  COMPLETED, 48 calls each, budget 48/75; treatment diversity 0.75 > 0.5
  threshold → **0 immigrants, preservation NOT triggered**; results in
  `results/final/e8_preservation/{control_off,treatment_on}/`. RQ-S4 /
  EXP-D **INCOMPLETE** (non-triggering).

- **E8 §18 PREPARED (2026-09-28, seed 43 replication, 0 calls):** fresh
  sheet `docs/authorization.md` **§18** for `e8_followup_ctrl_off` vs
  `e8_followup_treat_on` (seed 43), separate output dirs
  `results/final/e8_preservation_followup/{control_off,treatment_on}/`;
  guardrails **75 max / 60 expected per arm**, combined **150 / 120**;
  22-field fingerprints differ in exactly `diversity_preservation`;
  `scripts/run_e8_followup.py` gate closed (`E8_FOLLOWUP_AUTHORIZATION_GRANTED = False`);
  exact §18 string (2151 chars, sha256 `2b59832c…`) on file **never typed**;
  offline preflight `scripts/preflight_e8_followup.py` → **17 PASS / 0 FAIL**;
  23 new offline tests → suite **722 passed, 4 warnings**.
  Status: **E8 follow-up PREPARED / UNPERFORMED** — replication seed 43
  to cross threshold 0.5; original E8 results preserved; B4 untouched.

- **E13 EXECUTED / COMPLETED (2026-09-29, §19, 55/57 calls, 0 failed,
  cache 0/0):** robustness of a single fixed target genome —
  `R = max(0, 1 − 2·SD(f_i))`, k=3 identical re-evaluations × T18,
  cache OFF (independent samples), no tuning between repetitions.
  **Design clarification recorded before execution:** E1 did not persist
  evolved genomes; the three final evolved elites (reconstructed offline
  from lineage evidence) tie at 0.5556 with no documented tie-break, so
  E13's own ~55-call estimate (one genome × k=3 + probe) fixes the
  target to the **seed-42 primary evolved elite**
  `direct/concise/self_check/0.24` (`model=qwen2.5:1.5b`, system prompt
  `"You are a coding assistant."`) — an E13 pre-specified clarification,
  **not** an earlier rule and **not** a claim seed 42 was empirically
  superior; reconstructed evidence, not a persisted artifact.
  Guardrails recomputed from source: **ceiling 57** (3×18 + 1 probe +
  2 retry headroom), **expected 55**. **Result:** raw
  `[0.5, 0.5555555555555556, 0.5555555555555556]`, mean `0.5370`, sample
  SD `0.0321`, **R = 0.9358**, per-task consistency `0.9444` (17/18
  tasks identical across repetitions; only `ver_002` flipped
  `[False, True, True]`). Artifact
  `results/final/e13_robustness/result.json` (`config.json` before the
  first call, no cache file, no `failure.json`); receipt of the exact
  §19 string in its `authorization` block. Sheet
  `docs/authorization.md` **§19**; driver `scripts/run_e13.py` gate
  closed again (`E13_AUTHORIZATION_GRANTED = False`); preflight
  `scripts/preflight_e13.py` was run offline (17/17) before
  authorization. Status: **E13 EXECUTED / COMPLETED** — 1 authorized
  run; E1/E8/protected artifacts byte-identical (24/24 md5);
  B4 executed (E12 analysis-only, 0 new calls, 2026-09-29) / COMPLETED —
  `results/final/e12_efficiency/result.json`; E15 EXECUTED (§21, 2026-09-29, in-session confirmation, 84/243 calls, 0 failed) / COMPLETED — `results/final/e15_ten_gen/result.json`; E16 unchanged; E14 executed (§20, 2026-09-29) / COMPLETED — 5/5 arms, 240/495 calls, 0 failed (E13's outcome played no role in that design).
