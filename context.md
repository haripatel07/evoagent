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
| 8 | Research protocol (Phase 8A) + RQ infrastructure | Phase 8A VERIFIED (infrastructure); RQ1–RQ6 INCOMPLETE — mock-only placeholders (`results/phase8_rq*.json`) plus one genuinely-executed earlier artifact `results/research_result.json` (54 live calls, `oc/big-pickle` @ 127.0.0.1:20128, pop 2, single run). No real-LLM RQ conclusions. |
| 9 | Mutation strategy + diversity metric | VERIFIED (descriptive metric only, no significance claims) |
| 10 | Repository-level diagnosis/patch/evaluation scaffolding | VERIFIED (staged implementation; no arbitrary generated-code execution; allowlisted) |
| 11 | Dashboard + API (read-only, GET-only, stdlib HTTP) | VERIFIED |
| 12 | Finalization / research-status audit + halted pilot | Stage 1 audit VERIFIED; Stage 2 pilot BLOCKED before any LLM call; Stage 3 halted-pilot analysis VERIFIED; Stage 4A auth-gate diagnosis VERIFIED; Stage 4B+ UNPERFORMED |

**Phase 12 audit-only nature.** No real-LLM call was made during Phase 12. The pilot was designed and pre-flight was verified (Ollama `localhost:11434` reachable; `qwen2.5:1.5b` present, 986 MB), then execution was stopped before any call with the preserved reason `security_classifier_denied_execution_authorization_not_established`. `results/phase12_stage2_pilot/` records the honest stopped state (0 calls, no fabricated metrics). Phase 12's findings are **BLOCKED**, not success.

---

## 5. External Authorization / Classifier Limitation (verified fact)

- **There is no dedicated security-classifier implementation in this repository.**
- There is no legitimate, documented authorization workflow in the repository.
- The only repository reference to an `Authorization` header is `src/evoagent/llm/client.py` (line ~113), which sends `Authorization: Bearer <api_key>` to OpenAI-compatible providers. That is provider authentication, **not** an execution-authorization gate.
- The earlier halted pilot was stopped by an external/non-documented authorization mechanism. The exact observable reason is recorded verbatim in `results/phase12_stage2_pilot/result.json`: `security_classifier_denied_execution_authorization_not_established`.
- Per project policy: **real-LLM execution must not begin without explicit user authorization.** Authorization is pursued through the OpenCode-based checkpoint documented in `docs/authorization.md`.
- No local confirmation bypasses or weakens the external classifier. If execution is blocked, OpenCode stops and reports the exact observable reason; it does not retry automatically.

---

## 6. Real-LLM Execution Status

| Item | Status |
|---|---|
| Real-LLM execution in general | **BLOCKED pending explicit per-session user authorization** |
| Phase 12 Stage 2 small pilot | BLOCKED before calls (0 calls attempted) |
| Evidence of genuine live-provider Phase 6B/6C runs | **UNPERFORMED** — result artifacts record cache-only statistics (0 successful live calls) |
| Genuinely executed real-LLM artifact | `results/research_result.json` — 54 successful calls via `oc/big-pickle` @ `http://127.0.0.1:20128/v1` (historical, retained) |
| Cloud / paid APIs | Not used in any phase whose results are presented as verified. NVIDIA API was probed/validated for Phase 8 but produced no completed research result (376 transient failures recorded; infrastructure-only). **No cloud or paid fallback is permitted going forward.** |
| Claims of evolutionary improvement | **NONE** — no completed real-LLM run supports an improvement claim. |

---

## 7. Running Safe / Read-Only Functionality (no LLM calls)

The default deterministic path never contacts any LLM provider:

```bash
python -m pytest -q --ignore=tests/repo/test_evaluation.py   # 336 passed (excludes the pre-existing collection error, see §10)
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
- Test counts changed across phases (251 → 310 → 319 → 329 → 336 excluding the pre-existing `tests/repo/test_evaluation.py` collection error). Always verify by running the suite.

---

## 9. No Real-LLM Results to Report

Until a real-LLM run is executed under explicit authorization and its metrics verified, the repository must:
- record zero fabricated results,
- label outcome status honestly (VERIFIED / INCOMPLETE / UNPERFORMED / BLOCKED / FUTURE WORK),
- never present MockExecutor or cache-only output as a genuine experiment,
- never claim completion of real-LLM research without actual verified execution evidence.

---

## 10. Known Pre-existing Test Issue (must remain documented)

`tests/repo/test_evaluation.py` cannot be collected by pytest because its module basename `test_evaluation` collides with `tests/evaluation/test_evaluation.py` (import-file mismatch). Running `pytest -q` raises one collection error in `tests/repo/test_evaluation.py`; running with `--ignore=tests/repo/test_evaluation.py` currently yields **348 passed**. This issue is pre-existing, documented across Phases 11–12, and intentionally left unchanged.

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