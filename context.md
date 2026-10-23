# EvoAgent — Project Context

> **Purpose:** This file is the canonical, current-state source of truth for AI coding agents working on the EvoAgent minor project. Read this file before modifying, creating, or deleting project code.
>
> Historical/planning material from the original project context (initially stored as `context(1).md`) is preserved there and untouched. This file records the *current* architecture, verified status, and honest limits of the implementation.
>
> Note: `WORKLOG.md` and `context(1).md` are **intentionally gitignored** (by decision recorded in `.gitignore`) — they are local package evidence files and are not part of the git-tracked source tree. A fresh clone will not contain them.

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
| Dashboard | `dashboard/` + `frontend/` | Read-only `ResultLoader`, `Registry`, normalizer (`schema.py`), curated content (`content.py`), GET-only stdlib HTTP `api_server` serving `frontend/dist` (React + TypeScript, Vite build) |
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
| 8 | Research protocol (Phase 8A) + RQ infrastructure | Phase 8A VERIFIED (infrastructure). **Research executed 2026-09-27 → 2026-09-30 as experiments E0–E15: COMPLETED (27 `result.json` artifacts, 1,720 provider calls, 1,822 including E16); E16 PARTIALLY EXECUTED (`docs/authorization.md` §24, authorized in-session and spent 2026-10-06: arm `qwen1_5b` COMPLETED 48/99 calls, arm `llama3_2` INCOMPLETE 54/99 calls with no `result.json`; §25 recovery PREPARED / NOT AUTHORIZED / NOT EXECUTED, 0 calls).** RQ-1 answered (not demonstrated), RQ-S7 / efficiency / gene-importance / 10-gen answered descriptively, **RQ-S4 UNANSWERED**. Authoritative status: `docs/experiment.md` + `results/final/final_research/`. The `results/phase8_rq*.json` files remain mock-only infrastructure placeholders and are not research results. Historical artifact `results/research_result.json` (54 live calls, `oc/big-pickle` @ 127.0.0.1:20128, pop 2) is retained but never pooled with the new runs. |
| 9 | Mutation strategy + diversity metric | VERIFIED (descriptive metric only, no significance claims) |
| 10 | Repository-level diagnosis/patch/evaluation scaffolding | VERIFIED (staged implementation; no arbitrary generated-code execution; allowlisted) |
| 11 | Dashboard + API (read-only, GET-only, stdlib HTTP + React UI) | VERIFIED |
| 12 | Finalization / research-status audit + authorized small pilot | Stage 1 audit VERIFIED; Stage 2 first attempt BLOCKED before any call (preserved reason below); Stage 3 halted-pilot analysis VERIFIED; Stage 4A auth-gate diagnosis VERIFIED; Stage 4B authorization design VERIFIED; Stage 5 pilot entry-point + repair + authorized execution **COMPLETED** (2026-09-22, `results/phase12_opencode_pilot/`); the research program planned in §13 was then executed (E0–E15, COMPLETED; E16 PARTIALLY EXECUTED per §24 with the §25 recovery prepared, not authorized, not executed) |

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
| Research matrix E0–E16 | **E0–E15 COMPLETED** (2026-09-27 → 2026-09-30, 27 artifacts, 1,720 provider calls, local Ollama only, per-sheet authorization); **E16 PARTIALLY EXECUTED** (2026-10-06, `docs/authorization.md` §24 authorized and spent: arm `qwen1_5b` COMPLETED 48/99 calls, arm `llama3_2` INCOMPLETE 54/99 calls, no `result.json`; §25 recovery PREPARED / NOT AUTHORIZED / NOT EXECUTED, 0 calls); **1,822 provider calls total** |
| Cross-model comparison (second local model) | **E16 PARTIALLY EXECUTED** — `llama3.2:latest` (2.02 GB, the documented alternative) installed with user approval on 2026-10-06; §24 authorized in-session and SPENT the same day; arm `qwen1_5b` COMPLETED 48/99 calls (best 0.8333), arm `llama3_2` INCOMPLETE 54/99 calls (51 ok, 3 non-retryable `TimeoutError`, no `result.json`); gate closed again; §25 recovery prepared, not authorized, not executed (`ollama pull` still requires user approval for any further model) |
| Cloud / paid APIs | Not used in any phase whose results are presented as verified. NVIDIA API was probed/validated for Phase 8 but produced no completed research result (376 transient failures recorded; infrastructure-only). **No cloud or paid fallback is permitted going forward.** |
| Claims of evolutionary improvement | **NONE** — despite completed multi-generation runs, no arm beat the manual baseline (0.6111). E1 evolved mean 0.5069 vs baseline 0.6111 over 3 seeds; E4 random-search best 0.6111. The correct claim is *not demonstrated*, not *proven worse*. The Phase 12 pilot (fitness 0.0) remains a plumbing proof only. |

---

## 7. Running Safe / Read-Only Functionality (no LLM calls)

The default deterministic path never contacts any LLM provider:

```bash
python -m pytest -q --ignore=tests/repo/test_evaluation.py   # 1204 passed (excludes the pre-existing collection error, see §10)
python -m evoagent                                            # Review 1 deterministic experiment (MockExecutor, seed 42)
python scripts/plot_review1_results.py                        # fitness chart
python scripts/analyze_research_results.py                    # research artifact analysis (read-only)
python -m evoagent.dashboard.api_server                       # read-only dashboard: API + UI (GET only, localhost)
npm --prefix frontend run build                              # build the dashboard UI (once)
```

Reading benchmark/result artifacts (`.yaml`, `results/*.json`) is read-only and safe.

**Any real-LLM run requires:** (1) explicit current-session user authorization (see `docs/authorization.md`), (2) `EVOAGENT_LLM_MODEL` + a local provider such as Ollama at `http://localhost:11434`, and (3) the guardrails of the chosen runner. No cloud/paid fallback is permitted.

---

## 8. Known Documentation–Artifact Contradictions (to keep corrected)

Older documentation contains claims not supported by the result artifacts. These have been corrected in-place where applicable; the historical files retain the facts below:

- `results/real_llm_result.json`: `successful_calls=0`, `cache_hits=21`, `budget_used_calls=0` while recording fitness 1.00. It does **not** by itself prove a live provider run; earlier text claiming live execution is contradicted by the artifact.
- `results/smoke_llm_result.json`: `successful_calls=0`, `cache_hits=13`, `budget_used_calls=0`. No live-provider smoke run is evidenced.
- Test counts changed across phases (251 → 310 → 319 → 329 → 336 → 348 → 372 → 400 → 427 → 514 → 617 → 677 → 845 → 871 → 881 → 910 → 928 → 933 → 946 → 947 → 1062 → 1079 → 1081 → 1094 → 1168 → 1199 → 1202 → 1204, excluding the pre-existing `tests/repo/test_evaluation.py` collection error). Always verify by running the suite.

---

## 9. Real-LLM Results Status (honest)

Authorized real-LLM evidence now exists at two levels:

- **Plumbing proof (2026-09-22):** the Phase 12 OpenCode pilot (`results/phase12_opencode_pilot/`) — local Ollama, `qwen2.5:1.5b`, task `coding_001`, pop 2, gen 1, seed 42, 3 successful / 0 failed calls, fitness 0.0. Still *not* a research result.
- **Research (2026-09-27 → 2026-09-30):** the E0–E16 matrix — 28 completed `result.json` artifacts plus 1 honest `failure.json` under `results/final/`, 1,822 provider calls (1,720 for E0–E15 + 102 for E16), all under per-sheet in-session authorization with the gate closed afterwards. Synthesis: `results/final/final_research/`.

The repository must continue to:
- record zero fabricated results,
- label outcome status honestly (VERIFIED / INCOMPLETE / UNPERFORMED / BLOCKED / FUTURE WORK),
- never present MockExecutor or cache-only output as a genuine experiment,
- never claim completion of real-LLM research without actual verified execution evidence,
- never present the pilot's fitness 0.0 as evidence for or against evolutionary improvement.

---

## 10. Known Pre-existing Test Issue (must remain documented)

`tests/repo/test_evaluation.py` cannot be collected by pytest because its module basename `test_evaluation` collides with `tests/evaluation/test_evaluation.py` (import-file mismatch). Running `pytest -q` raises one collection error in `tests/repo/test_evaluation.py`; running with `--ignore=tests/repo/test_evaluation.py` currently yields **1204 passed**. This issue is pre-existing, documented across Phases 11–12, and intentionally left unchanged.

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

**Research status: E0–E15 finished and immutable; E16 partial.** E0–E15 are COMPLETED and their evidence is immutable; E16 (cross-model) is **PARTIALLY EXECUTED** (`docs/authorization.md` §24 — authorized in-session and spent 2026-10-06: arm `qwen1_5b` COMPLETED 48/99 calls, arm `llama3_2` INCOMPLETE 54/99 calls with no `result.json`) — the gate is closed again and §24 never resumes an incomplete batch; the §25 recovery sheet exists but its confirmation string has never been typed, so recovery requires a fresh in-session authorization. Any real-LLM execution — E16, a replication, or any re-run — requires a **new** explicit per-session authorization against a fresh sheet in `docs/authorization.md`; approval is never inferred, ceilings are never reset, and cloud/paid fallback remains forbidden.

**For a reviewer, the entry points are:** `README.md` → `results/final/final_research/RQ_EVIDENCE_SYNTHESIS.md` → `results/final/final_research/INTEGRITY_AUDIT.md` → `docs/experiment.md`.

## 13. Project Completion Cycle (Phases A–I) — final position

The original completion plan was tracked as Phases A–I. **The cycle is complete except for the second E16 arm (arm `llama3_2` incomplete — `docs/authorization.md` §24) and its §25 recovery (prepared, not authorized, not executed).**

| Phase | Scope | Status |
|---|---|---|
| A | Documentation/implementation audit (completion matrix) | **COMPLETED** (2026-09-22) — RQ/EXP/BASE/P8/P12/SC status matrix delivered |
| B | Engineering gap plan + master experiment matrix | **COMPLETED** (2026-09-22) — engineering items **A1–A14** and matrix **E0–E16** (batches B0–B6) delivered as design |
| C | Documentation reconciliation | **COMPLETED** (2026-09-22) — 7 docs reconciled |
| D (engineering) | A1–A14 in batches D1–D5 (tests + engineering only; no LLM) | **COMPLETED** (2026-09-22) — all of A1–A14 IMPLEMENTED + TESTED |
| E–I | Experiments E0–E16, analysis, final report | **E0–E15 COMPLETED** (2026-09-22 → 2026-09-30, 27 artifacts, 1,720 calls); **E16 PARTIALLY EXECUTED** (§24, 102 calls; §25 recovery prepared, not authorized, not executed); analysis (E12) and synthesis (`final_research/`) COMPLETED; **RQ-S4 UNANSWERED** |

### Execution batches — final status

| Batch | Scope | Final status |
|---|---|---|
| B0 | E0 instrumentation calibration | **COMPLETED** (2026-09-22, 12/20 calls) |
| B1 | E1 (3-seed evolution) + E3 baseline + E2/E4 baselines | E1 **COMPLETED_VIA_RECOVERY** (2026-09-27, 417/669 after one partial attempt 2026-09-22 and one authorized-run failure 2026-09-23); E2 **COMPLETED** (19/21); E4 **COMPLETED via §12 resume** (217/219 after an honest attempt-1 `failure.json`) |
| B2 (authorization label) | E2 + E4 | **COMPLETED** 2026-09-27 — 236/240 combined; see `docs/authorization.md` §11 for the label note |
| B3 / B3A | E5–E11 ablation arms | **EXECUTED** 2026-09-28 under §14 (ceiling 685): 8/9 Group A arms COMPLETED, `e11_pop_6` **COMPLETED_VIA_RECOVERY** under §15 (73/111); 5 Group B reuse arms **FINALIZED read-only** under §16 (0 new calls); 388/685 total |
| B3 (E8) | E8 diversity preservation + 2 replications | **COMPLETED** — §17 (seed 42, 2026-09-28), §18 follow-up (seed 43, 2026-09-28), §19 follow-up (seed 44, 2026-09-30); trigger never fired in any replication; the `docs/authorization.md` §17, §18 and §19 status text was never updated and still reads PREPARED / UNPERFORMED (superseded by the artifacts); RQ-S4 remains **UNANSWERED** |
| B4 | E12 efficiency analysis | **COMPLETED** (analysis-only, 0 new calls, 2026-09-29) |
| B5 | E13 robustness, E14 ablation, E15 10-generation | **COMPLETED** 2026-09-29 — **E13 EXECUTED (§20) / COMPLETED** 55/57 calls (R = 0.9358); **E14 EXECUTED (§21) / COMPLETED** 240/495 calls (5/5 arms); **E15 EXECUTED (§22) / COMPLETED** 84/243 calls (10 generations) |
| B6 | E16 cross-model | **PARTIALLY EXECUTED** (`docs/authorization.md` §24, authorized and spent 2026-10-06) — arm `qwen1_5b` COMPLETED 48/99 provider calls (best 0.8333); arm `llama3_2` INCOMPLETE 54/99 provider calls (51 ok, 3 non-retryable `TimeoutError`), no `result.json`, driver exit 4; gate closed again; §25 recovery prepared, not authorized, not executed, 0 provider calls |

> **§-numbering crosswalk (2026-10-06):** `docs/authorization.md` headings are the current numbers — **E13 = §20, E14 = §21, E15 = §22, E8 follow-ups = §18 and §19** — while the drivers, typed confirmation strings and result artifacts keep the numbers they were executed with (E13 §19, E14 §20, E15 §21) as evidence. The §17, §18 and §19 headings themselves still read PREPARED / NOT AUTHORIZED / NOT EXECUTED although all three batches ran.

### Engineering items A1–A14

All of **A1–A14 are IMPLEMENTED + TESTED**, and every item has since been **empirically exercised** by the batches above except: **A4 diversity *preservation*** (implemented 2026-09-28, executed 3×, **never triggered**) and **A11 tool usage** (**NOT EVALUABLE** — no tool layer exists). The item-by-item exercise table is in `docs/architecture.md`.

### Where the full record lives

`context.md` intentionally no longer carries the step-by-step execution narrative; it was always duplicated elsewhere. The authoritative sources are:

- **Chronological work log:** `WORKLOG.md` (every session, 2026-08-17 → 2026-09-30) — *local package file, gitignored.*
- **Authorization record:** `docs/authorization.md` (every sheet §1–§23, exact confirmation strings, gate open/close events).
- **Methodology + matrix:** `docs/experiment.md`.
- **Evidence synthesis:** `results/final/final_research/RQ_EVIDENCE_SYNTHESIS.md`, `INTEGRITY_AUDIT.md`, `KEY_MEASURED_RESULTS.json`, `EVIDENCE_INVENTORY.json`, `LIMITATIONS_AND_UNAVAILABLE.md`.
- **Original historical context:** `context(1).md` (unchanged) — *local package file, gitignored.*

**Honesty constraints that still apply (verbatim, still binding):**

- Labels stay honest: VERIFIED / INCOMPLETE / UNPERFORMED / BLOCKED / FUTURE WORK.
- Never present mock, cache-only, partial, or failed-run output as a completed result.
- Never fabricate significance; single-seed results are descriptive only.
- Protected artifacts (`results/final/**`, `benchmarks/**`) are immutable — verified by md5 in `tests/experiments/test_b3_batch.py`.
- Every gate ships closed; `"continue"` is not approval; ceilings are never reset. (Enforced by `tests/experiments/test_driver_gates.py`, added 2026-10-06 together with closing the three gates that had been left open after the authorized 2026-09-27 batches.)
- Cloud and paid APIs remain forbidden.

**Not applicable / out of scope (unchanged):** co-evolution (not in the original plan); tool usage evaluation (no tool layer exists); monetary cost (local Ollama, `not_measured`); significance testing (single-seed descriptive claims per the validity rules).
