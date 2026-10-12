# EvoAgent Architecture


## Overview


EvoAgent is an evolutionary AI-agent framework in which candidate agent configurations are represented as genomes and optimized over multiple generations.


## System Architecture


```text
                  Benchmark Tasks
                        |
                        v
                +---------------+
                |   Population  |
                | Agent Genomes |
                +-------+-------+
                        |
                        v
                +---------------+
                |    Executor   |
                +-------+-------+
                        |
                        v
                +---------------+
                |   Evaluator   |
                +-------+-------+
                        |
                        v
                +---------------+
                | Fitness Score |
                +-------+-------+
                        |
                        v
                +---------------+
                |   Selection   |
                |  Tournament   |
                +-------+-------+
                        |
                        v
                +---------------+
                |    Mutation   |
                +-------+-------+
                        |
                        v
                +---------------+
                |    Elitism    |
                +-------+-------+
                        |
                        v
                 Next Generation
                        |
                        +----------+
                                   |
                                   v
                              Evaluation
```

## Major Components

### Agent Genome

Represents the configurable properties of an AI agent.

Current genome parameters:

- Model configuration
- System prompt
- Planning strategy
- Reasoning strategy
- Verification strategy
- Temperature

### Population

A population contains multiple candidate agent genomes.

### Executor

The executor evaluates a genome against a benchmark task.

Two implementations share the same `AgentExecutor` interface:

```text
AgentExecutor (abstract)
   |
   +---- MockExecutor  (deterministic; default for tests and experiments)
   |
   +---- LLMExecutor   (real execution via a pluggable LLMClient)
                   |
                   +---- OpenAICompatibleClient (stdlib HTTP, env-driven)
```

`AgentExecutionResult` is the common output type, so `Evaluator` and `FitnessCalculator` behave identically for both executors.

### Agent Abstraction (Phase 5)

```text
Agent Genome
     ↓
AgentConfig   (concrete runnable configuration derived from the genome)
     ↓
Agent         (id + AgentConfig, the runnable unit)
     ↓
AgentExecutor
```

- `AgentConfig.from_genome(genome)` maps an evolved genome to a validated, immutable runnable configuration.
- `Agent.from_genome(agent_id, genome)` creates a runnable agent.
- Prompt builders in `agents/prompts.py` turn the genome's `system_prompt` and active strategies into the final system prompt, and build the user prompt from a benchmark task.
- `LLMExecutor` keeps agent logic (prompt building, result wrapping) separate from provider implementation (`LLMClient`).

### Provider Layer (Phase 5)

`src/evoagent/llm/`

- `LLMSettings` — provider-level, environment-driven configuration (base URL, optional API key, timeout, max tokens). Defaults to a local OpenAI-compatible endpoint (e.g. Ollama) so no paid provider or hard-coded key is required.
- `LLMClient` — abstract completion interface.
- `OpenAICompatibleClient` — standard-library (`urllib`) client for any OpenAI-compatible `/chat/completions` endpoint.
- `LLMError` — raised on provider failures and invalid responses; carries a `retryable` flag so transient failures (HTTP 408/429/5xx, connection errors) can be retried while permanent errors are surfaced immediately. `LLMExecutor` converts it into an `AgentExecutionResult` with `success=False` so evolution can continue.

Environment variables:

```text
EVOAGENT_LLM_BASE_URL    (default: http://localhost:11434/v1)
EVOAGENT_API_KEY         (optional; also EVOAGENT_LLM_API_KEY / OPENAI_API_KEY)
EVOAGENT_LLM_TIMEOUT     (default: 60.0)
EVOAGENT_LLM_MAX_TOKENS  (default: 512)
```

No API key is ever hard-coded.

### Execution Infrastructure (Phase 6A)

Phase 6A adds safe, observable guardrails around the real LLM path without changing the provider client interface or the evolution engine.

`LLMExecutionConfig` (in `llm/config.py`, nested on `ExperimentConfig.llm`) controls:

```text
max_calls              hard cap on provider calls per run (None = unlimited)
max_retries            retry attempts after a transient failure
retry_delay_seconds    delay between retry attempts
use_cache              serve identical calls from cache when enabled
cache_path             optional JSON file for cache persistence
timeout_seconds        per-run timeout override (None = LLMSettings default)
```

`LLMExecutor` optionally composes its client in three stacking layers (outer → inner):

```text
RetryingLLMClient     retries transient LLMError/URLError failures up to
                      max_retries; permanent errors re-raised immediately
CachingLLMClient      checks an LLMCache before calling the provider; only
                      successful outputs are stored (failures never cached)
BudgetedLLMClient     charges each provider attempt against an ExecutionBudget
                      and raises BudgetExhaustedError BEFORE any provider call
                      once the budget is consumed
OpenAICompatibleClient  raw provider call
```

Key design decisions:

- Wrap order keeps retries free of cache-tainted results: a failed call is never cached, so a retry always issues a real provider attempt (and re-consumes budget per attempt).
- Cache hits are free: they do not consume budget.
- Budget exhaustion is a permanent, non-retryable `LLMError`; it is raised before any provider call and is not counted as a failed attempt.
- `LLMCache` is in-memory with optional JSON write-through persistence; keys are SHA-256 digests of every completion input (model, prompts, temperature, max_tokens).
- `LLMExecutor.execution_stats()` reports `successful_calls`, `failed_calls`, `retries`, `cache_hits`, `cache_misses`, `budget_max_calls`, `budget_used_calls`, `budget_remaining`, and `budget_exhausted`.

All defaults (`max_calls=None`, `max_retries=0`, `use_cache=False`) keep Phase 5 behavior byte-for-byte identical, so the deterministic baseline and the Review 1 experiment are unchanged. Real evolution runs using these guardrails are Phase 6B/6C.

### Smoke Experiment (Phase 6B)

Phase 6B adds a self-contained smoke experiment (`src/evoagent/experiments/smoke.py`, invoked via `python -m evoagent.smoke`) that proves the full real-LLM evolutionary pipeline works end-to-end: provider → LLMClient → LLMExecutor → Agent → tasks → Evaluator → Fitness → EvolutionEngine → next generation → persisted results.

Smoke defaults: `population_size=3`, `generations=2`, seed `42`, 2 tasks (`benchmarks/smoke_llm_tasks.yaml`).

Safety sequence: a preflight probe executes a trivial completion before any evolutionary cost is incurred. If the provider is unreachable or the model is unsupported, the run aborts immediately with `SmokeExperimentError`. After the run, `budget_exhausted` or `failed_calls > 0` raises `SmokeExperimentError` after the full run completes (result not persisted as success).

Results are persisted at `results/smoke_llm_result.json` with metadata: provider model, configuration, guardrails, execution statistics, and fitness progression. The fixed seed controls only evolutionary randomness; LLM outputs are non-deterministic so identical fitness values across runs are not expected.

The smoke experiment is entirely opt-in. The default `python -m evoagent` remains Review 1 (MockExecutor, byte-for-byte identical JSON, zero external calls).

`EvolutionResult` now carries an optional `metadata: dict | None` field. `ExperimentRunner.save_result()` uses `model_dump(exclude_none=True)` so that Review 1 results remain byte-for-byte identical when metadata is absent.

### First Real-LLM Experiment (Phase 6C)

Phase 6C (`src/evoagent/experiments/real_llm.py`, invoked via `python -m evoagent.real_llm`) is the first genuine, cost-controlled real-LLM experiment. It runs the exact same provider-backed pipeline as the smoke experiment at a slightly larger population (default `population_size=5`, `generations=2`, seed `42`), reusing the small LLM benchmark (`benchmarks/smoke_llm_tasks.yaml`).

New wiring introduced for Phase 6C:

- `EvolutionEngine(record_best_genomes=True)` persists the best genome of every generation as `GenerationResult.best_genome` (a genome dict). The flag is opt-in and defaults to False, so the deterministic Review 1 output stays byte-for-byte identical.
- `ExperimentConfig.record_best_genomes` (default False) and `ExperimentConfig.temperature_min`/`temperature_max` (defaults 0.0/1.0) drive the runner; `PopulationFactory` accepts the same temperature range so an experiment can bound initial temperatures for more stable (more reproducible) outputs. Lowering `temperature_max` (Phase 6C default 0.4) is a deliberate reproducibility choice; mutation may still explore higher temperatures.
- `run_real_llm_experiment()` mirrors the smoke runner (env model resolution, preflight probe, post-run validation) and never silently falls back to the MockExecutor.
- Persisted metadata records provider/model, full configuration (population, generations, mutation, selection, elitism, seed, temperature range, benchmark), guardrails, execution statistics, fitness progression, a generation-0 vs. final comparison, the best genome of every generation, an explicit nondeterminism note, and a limitations note. The API key is reduced to `api_key_configured: bool`; no secret is ever persisted.

Shared runner support (`src/evoagent/experiments/runner_support.py`) holds the model resolution, guardrail builder, preflight probe, and execution validation used by both the Phase 6B smoke and Phase 6C real experiments.

### Evaluator

Compares the generated output against the expected benchmark output.

### Fitness Calculator

Aggregates task-level evaluation results into an overall fitness score.

### Tournament Selection

Selects stronger individuals from the population using tournament-based selection.

### Mutation

Modifies genome parameters to produce new candidate agents.

### Elitism

Preserves the highest-performing individual between generations.

### Evolution Loop

The evolutionary loop is:

```text
Initialize Population
        |
        v
Evaluate Population
        |
        v
Calculate Fitness
        |
        v
Select Individuals
        |
        v
Mutate Selected Individuals
        |
        v
Preserve Elite
        |
        v
Create Next Generation
        |
        +----> Repeat
```

## Experiment and Evaluation Architecture

Research experiments are built from three layers:

```text
scripts/run_e*.py            gated driver: authorization flag, loopback guard,
   |                         preflight probe, config written before any call
   v
src/evoagent/experiments/    experiment module: config contract, guardrail
   |                         builder, run loop, result/failure writers
   v
results/final/<experiment>/  config.json  state.json  cache  result.json
                             (+ failure.json / resume.json when applicable)
```

Key properties:

- **Task sets.** `T18` is the full research benchmark (18 tasks); `T6` is a fixed one-per-category subset. Task sets are never mixed inside a comparison.
- **Cache isolation.** Each experiment and each compared arm owns its cache file; seeds in a multi-seed run get separate files. Caches are never shared across arms or seeds, and robustness runs (E13) use cache OFF so repetitions are independent samples.
- **Budgets.** Guardrail ceilings are recomputed from source (`build_llm_guardrails` / `build_research_llm_guardrails`) rather than carried over from earlier sheets, and are never reset by a recovery run: prior usage is pre-charged via `LLMExecutor.seed_prior_usage()`.
- **Protected artifacts.** 24 artifacts (E0/E1/E2/E4 results and caches, frozen Review 1 benchmark and result, diagnostic, historical research artifact, pilot result) are md5-pinned and asserted unchanged by `tests/experiments/test_b3_batch.py::test_protected_artifacts_are_unchanged`.
- **Analysis.** E12 is analysis-only (zero provider calls) over the recorded artifacts; `scripts/analyze_research_results.py` is the read-only reporting path.

## Safety and Fail-Closed Design

The project runs against a local LLM provider under an explicit authorization protocol. The safety properties are structural, not advisory:

- **Gates ship closed.** Every real-LLM driver defines its authorization constant as `False` and its confirmation string as empty. Flipping a gate requires typing the exact confirmation string from `docs/authorization.md` in the executing session; the received string is stored in the artifact's `authorization` block. `"continue"` is not approval.
- **Fail-closed accounting.** `BudgetedLLMClient` raises before any provider call once the budget is spent. Budget ceilings are never reset; a recovery pre-charges prior usage plus an accounting reserve and checks against the conservative upper bound, not the favorable estimate.
- **Loopback-only.** Drivers verify the endpoint is a loopback address before running; a remote or cloud endpoint is refused. Cloud and paid providers are forbidden outright.
- **Honest failure records.** A run that fails validation writes `failure.json` with the real counters and partial progress, and never writes `result.json`. An existing `result.json` is never overwritten.
- **No mock fallback.** Research runners reject a `MockExecutor` explicitly rather than silently degrading to it.
- **No arbitrary code execution.** The repository layer is allowlisted and bounded; the code/AI benchmark never executes model-generated code.
- **Read-only surfaces.** The dashboard is GET-only with a bounded, path-safe loader; analysis scripts do not write to `results/`.
- **No secrets at rest.** An API key is reduced to an `api_key_configured` boolean in persisted metadata.

---

## Later Phases (7A–12) — overview

This file originally ended at Phase 6C; the overview below covers Phases 7A–12. Details and per-phase status labels (VERIFIED / INCOMPLETE / UNPERFORMED / BLOCKED / FUTURE WORK) live in `context.md`. The pilot's authorized completion (2026-09-22) and the planned A1–A14 engineering architecture are recorded at the end of this file.

### Phase 7A / 7B — Additive deterministic benchmarks

- `benchmarks/research_tasks.yaml` — 18 tasks × 6 categories × 3 difficulties, deterministic partial-credit scoring (`exact`, `accepted`, `contains`, `json_keys`), no LLM-as-a-judge, no network.
- `benchmarks/code_ai_tasks.yaml` — 10 tasks × 8 code-capability categories, `code_ai` tags, deterministic scoring **without** executing code; additive, id-disjoint.
- Evaluation stays deterministic and prompt-free; scoring contracts embed in each task's YAML.

### Phase 8A — Research protocol

- `src/evoagent/experiments/research.py` (`ResearchExperimentConfig`, `BaselineConfig`, `run_research_experiment()`, `build_research_llm_guardrails()`), pure metrics in `research_metrics.py`.
- Compares a manual baseline, initial population (generation 0), and evolved population (final generation); per-category analysis; improvement metrics (relative `None` when initial is 0); repeated runs use seeds `seed + run_index`; summaries are descriptive (mean/SD via stdlib `statistics` only) — no significance tests, no improvement claims.
- Rejects `MockExecutor` for research orchestration; requires `EVOAGENT_LLM_MODEL`; probes provider before spending; fails if budget exhausts or provider failures occur; persists benchmark identity (path + SHA-256 digest); secrets reduced to `api_key_configured`.
- Genuinely-executed live artifact: `results/research_result.json` (54 successful calls, `oc/big-pickle` @ `127.0.0.1:20128`, population 2, single run, seed 42). The intended 3-run NVIDIA study (max_calls 381) was **NOT executed** (376 transient failures recorded; cloud/paid APIs now forbidden).

### Phase 9 — Mutation strategies and population diversity

- `GenomeMutator` strategy configurable (default INDEPENDENT per-categorical-gene mutation); deterministic seeded mutation sequence preserved.
- Population diversity metric is descriptive; no statistical significance is claimed.

### Phase 10 — Repository-level diagnosis/patch scaffolding

- `src/evoagent/repo/`: `inspector`, `context_extractor`, `diagnosis`, `patch`, `patch_evaluator`, `evaluation`, `execution` (allowlisted), `workflow`, `models`. Note: `context_extractor` is Stage-1 scaffolding that is **not yet wired into `workflow` and has no dedicated test** — it is kept, documented, and intentionally not silently deleted.
- Scaffolding only: does **not** execute arbitrary generated code; bounded/allowlisted; no live repository benchmark.

### Phase 11 — Read-only dashboard and API

- `src/evoagent/dashboard/`: `result_loader.py` (bounded, read-only, path-safe), `registry.py` (discovery confined to `results/final/**` + a fixed list of historical `results/*.json`; an API id is matched against the discovered set, never joined onto a path), `schema.py` (normalizes heterogeneous `result.json` shapes; missing fields stay `null` = "Not recorded"), `content.py` (documented RQ/limitation text plus figures read from artifacts at request time), `api_server.py` (stdlib `http.server`, GET-only, CORS-open for the local UI, serves the built bundle).
- API: `/api/health`, `/api/summary`, `/api/experiments`, `/api/experiments/{id}`, `/api/research-questions`, `/api/evidence`, `/api/limitations`, `/api/system` (legacy `/health` and `/experiments*` aliases kept).
- Frontend: `frontend/` — React + TypeScript, hash routing, Recharts; Vite production build served from `frontend/dist` with an extension allowlist and containment check; unknown paths fall back to `index.html`.
- Start: `python -m evoagent.dashboard.api_server` (build the UI first with `npm --prefix frontend run build`).

### Phase 12 — Finalization, audit, stopped first attempt, authorized pilot COMPLETED

- Stage 1 audit **VERIFIED**; Stage 2 first attempt **BLOCKED before any call** (`results/phase12_stage2_pilot/` records 0 calls and the preserved reason `security_classifier_denied_execution_authorization_not_established`); Stage 4A auth-gate diagnosis **VERIFIED** (no in-repo classifier, no auth workflow, only the provider `Authorization` Bearer header in `llm/client.py`); Stage 4B authorization workflow design **VERIFIED** (`docs/authorization.md`).
- **Stage 5 pilot entry-point repair + authorized execution COMPLETED (2026-09-22):** `src/evoagent/experiments/pilot.py` repaired (5 edits restoring `_run_authorized_experiment`, `write_honest_probe_failure`, honest-failure gating, real call-counts); attempt 3 under explicit per-session authorization succeeded — local Ollama only (`http://localhost:11434/v1`), model `qwen2.5:1.5b`, task `coding_001` (arithmetic → `14`), population 2, generations 1, seed 42, budget 5, timeout 30 s, retries 1, cache disabled, output `results/phase12_opencode_pilot/`. Result: `status=COMPLETED`, 3 successful / 0 failed calls, budget 3/5 used, best fitness 0.0 honestly recorded, `authorization.granted=true`. No cloud/paid fallback. See `docs/authorization.md` and `results/phase12_opencode_pilot/result.json`.
- The Phase 6B/6C result artifacts remain **cache-only** (`successful_calls: 0`); they do not evidence live runs.
- Further real-LLM research runs (matrix E0–E16, `docs/experiment.md`) require a **new** per-session authorization per batch; cross-model comparison (E16) is **E16 PARTIALLY EXECUTED** (`docs/authorization.md` §24, authorized in-session and spent 2026-10-06) — the alternative second model `llama3.2` was installed with user approval on 2026-10-06 and batch B6 then ran: arm `qwen1_5b` COMPLETED (48/99 calls), arm `llama3_2` INCOMPLETE (54/99 calls, no `result.json`). The gate is closed again and §24 never resumes that batch; the **§25** recovery sheet is PREPARED / NOT AUTHORIZED / NOT EXECUTED (0 calls).

## Planned Engineering Architecture (A1–A14) — Phase D status labels

Labels for everything below: **IMPLEMENTED + TESTED** = in source and covered by offline tests (Phase D); **EMPIRICALLY UNVERIFIED** = no live-LLM run has exercised the feature; **NOT IMPLEMENTED** = designed only. **Status labels corrected 2026-09-22:** A4 = diversity recording/preservation; A5 = lineage (Phase D numbering).

§ numbers below are the **current `docs/authorization.md` heading numbers** (E14 = §21, E15 = §22); the drivers and result artifacts keep the numbers typed during execution (E14 §20, E15 §21).

| Item | Design summary | Label |
|---|---|---|
| A1 Crossover | `GenomeCrossover` uniform per-gene crossover; off by default; config flag | IMPLEMENTED + TESTED (D2); EMPIRICALLY UNVERIFIED |
| A2 LLM-guided mutation | `LLGuidedMutator` charged against call budget; documented random fallback; never silent | IMPLEMENTED + TESTED (D4); EMPIRICALLY UNVERIFIED |
| A3 Mutation-strategy config | `ExperimentConfig.mutation_strategy: independent\|block\|single\|llm_guided`; none = rate 0.0 | IMPLEMENTED + TESTED (D1); EMPIRICALLY UNVERIFIED |
| A4 Diversity recording/preservation | `GenerationResult.diversity` + `diversity_population_size` (`unique_genome_ratio`); optional preservation (immigrants): `EvolutionEngine` immigrant path + `ExperimentConfig.diversity_preservation` / `diversity_threshold` / `immigrant_rate` (2026-09-28), remains out of A1–A14 critical path (off by default) | Recording IMPLEMENTED + TESTED (D1); preservation IMPLEMENTED + TESTED (2026-09-28, offline suite); empirically exercised — E8 (§17) EXECUTED / COMPLETED 2026-09-28 and both follow-ups (§18, §19) EXECUTED / COMPLETED 2026-09-30 against the real provider, diversity preservation **never triggered** in any of the three runs, so RQ-S4 stays UNANSWERED |
| A5 Lineage | `parent_ids`, `origin`, qualified ids `g{gen}:{id}`; `record_lineage` flag | IMPLEMENTED + TESTED (D1); EMPIRICALLY UNVERIFIED |
| A6 Failure analysis | Layer/category `FailureEvent` taxonomy; task failure ≠ infra failure | IMPLEMENTED + TESTED (D2); EMPIRICALLY UNVERIFIED |
| A7 Robustness | `R = max(0, 1 − 2·SD(f_i))`, k=3 re-evaluations + per-task consistency | IMPLEMENTED + TESTED (D5); EMPIRICALLY UNVERIFIED |
| A8 Latency | `perf_counter` at client boundary; mean/median/p95/max aggregates | IMPLEMENTED + TESTED (D3); EMPIRICALLY UNVERIFIED |
| A9 Token usage | Capture `data.get("usage")` at client; if absent → `available=false`, never estimated; native Ollama API has `prompt_eval_count`/`eval_count` but executor speaks `/v1` only; compat `stream_options.include_usage` documented, presence unverified until first live call | IMPLEMENTED + TESTED (D3); EMPIRICALLY UNVERIFIED |
| A10 Cost convention | `provider_monetary_cost: not_applicable_local_ollama`; `local_execution_cost: not_measured`; wall-clock only | IMPLEMENTED + TESTED (D3); EMPIRICALLY UNVERIFIED |
| A11 Tool usage | **NOT EVALUABLE** — no tools in genome/prompts/executor; documented as out of scope | IMPLEMENTED + TESTED as NOT EVALUABLE (D3) |
| A12 Random-search baseline | K = pop×gens sampled genomes, equal evaluation budget | IMPLEMENTED + TESTED (D4); EMPIRICALLY UNVERIFIED |
| A13 Ablation / frozen genes | Control + frozen-gene arms over mutable genes (planning/reasoning/verification/temperature; model+system_prompt fixed per experiment) | IMPLEMENTED + TESTED (D4); empirically exercised — experiment E14 EXECUTED / COMPLETED (§21, 2026-09-29; 5/5 arms, 240/495 calls, 0 failed; single-seed descriptive, no significance claims) |
| A14 10-generation readiness | Structural support for 10-gen experiment on T6 (config/engine/diversity/lineage/guardrails/serialization) | IMPLEMENTED + TESTED (D5); EMPIRICALLY EXERCISED — experiment E15 EXECUTED / COMPLETED (§22, 2026-09-29, in-session confirmation, 84/243 calls, 0 failed; 10 generations recorded; single-seed descriptive) |

**Subsequent empirical exercise (2026-09-27 → 2026-09-29).** The labels above are Phase D labels (2026-09-22). Most items were later exercised by authorized experiments; the row-by-row evidence is in `docs/experiment.md` and the final synthesis:

| Item | Exercised by | Outcome |
|---|---|---|
| A1 crossover | E7 | COMPLETED (single seed, descriptive) |
| A2 LLM-guided mutation | E6 | COMPLETED (2 documented fallbacks to random) |
| A3 mutation strategy | E5, E9 | COMPLETED |
| A4 diversity recording | all runs | exercised throughout |
| A4 diversity preservation | E8, E8_FOLLOWUP, E8_FOLLOWUP2 | executed in 3 replications but **never triggered** — RQ-S4 remains unanswered |
| A5 lineage | E0 onward | exercised (E0 initial-only; later runs recorded) |
| A6 failure analysis | E4, E11 pop 6 | exercised via preserved `failure.json` records |
| A7 robustness | E13 | COMPLETED (R = 0.9358, k=3, descriptive) |
| A8 latency / A9 tokens / A10 cost | E0, E12 | exercised on the live path; E12 analysis-only |
| A11 tool usage | — | NOT EVALUABLE (no tool layer exists) |
| A12 random-search baseline | E4 | COMPLETED |
| A13 ablation | E14 | COMPLETED (already noted in the table) |
| A14 10-generation | E15 | COMPLETED (already noted in the table) |

Current evolution path: tournament selection → configurable mutation → optional crossover → elitism → next generation. Genome genes: `model`, `system_prompt`, `planning_strategy`, `reasoning_strategy`, `verification_strategy`, `temperature` (4 mutable: planning, reasoning, verification, temperature).

