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

Major Components
Agent Genome

Represents the configurable properties of an AI agent.

Current genome parameters include:

Model configuration
System prompt
Planning strategy
Reasoning strategy
Verification strategy
Temperature
Population

A population contains multiple candidate agent genomes.

Executor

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

Agent Abstraction (Phase 5)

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

Provider Layer (Phase 5)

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

Execution Infrastructure (Phase 6A)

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

Smoke Experiment (Phase 6B)

Phase 6B adds a self-contained smoke experiment (`src/evoagent/experiments/smoke.py`, invoked via `python -m evoagent.smoke`) that proves the full real-LLM evolutionary pipeline works end-to-end: provider → LLMClient → LLMExecutor → Agent → tasks → Evaluator → Fitness → EvolutionEngine → next generation → persisted results.

Smoke defaults: `population_size=3`, `generations=2`, seed `42`, 2 tasks (`benchmarks/smoke_llm_tasks.yaml`).

Safety sequence: a preflight probe executes a trivial completion before any evolutionary cost is incurred. If the provider is unreachable or the model is unsupported, the run aborts immediately with `SmokeExperimentError`. After the run, `budget_exhausted` or `failed_calls > 0` raises `SmokeExperimentError` after the full run completes (result not persisted as success).

Results are persisted at `results/smoke_llm_result.json` with metadata: provider model, configuration, guardrails, execution statistics, and fitness progression. The fixed seed controls only evolutionary randomness; LLM outputs are non-deterministic so identical fitness values across runs are not expected.

The smoke experiment is entirely opt-in. The default `python -m evoagent` remains Review 1 (MockExecutor, byte-for-byte identical JSON, zero external calls).

`EvolutionResult` now carries an optional `metadata: dict | None` field. `ExperimentRunner.save_result()` uses `model_dump(exclude_none=True)` so that Review 1 results remain byte-for-byte identical when metadata is absent.

First Real-LLM Experiment (Phase 6C)

Phase 6C (`src/evoagent/experiments/real_llm.py`, invoked via `python -m evoagent.real_llm`) is the first genuine, cost-controlled real-LLM experiment. It runs the exact same provider-backed pipeline as the smoke experiment at a slightly larger population (default `population_size=5`, `generations=2`, seed `42`), reusing the small LLM benchmark (`benchmarks/smoke_llm_tasks.yaml`).

New wiring introduced for Phase 6C:

- `EvolutionEngine(record_best_genomes=True)` persists the best genome of every generation as `GenerationResult.best_genome` (a genome dict). The flag is opt-in and defaults to False, so the deterministic Review 1 output stays byte-for-byte identical.
- `ExperimentConfig.record_best_genomes` (default False) and `ExperimentConfig.temperature_min`/`temperature_max` (defaults 0.0/1.0) drive the runner; `PopulationFactory` accepts the same temperature range so an experiment can bound initial temperatures for more stable (more reproducible) outputs. Lowering `temperature_max` (Phase 6C default 0.4) is a deliberate reproducibility choice; mutation may still explore higher temperatures.
- `run_real_llm_experiment()` mirrors the smoke runner (env model resolution, preflight probe, post-run validation) and never silently falls back to the MockExecutor.
- Persisted metadata records provider/model, full configuration (population, generations, mutation, selection, elitism, seed, temperature range, benchmark), guardrails, execution statistics, fitness progression, a generation-0 vs. final comparison, the best genome of every generation, an explicit nondeterminism note, and a limitations note. The API key is reduced to `api_key_configured: bool`; no secret is ever persisted.

Shared runner support (`src/evoagent/experiments/runner_support.py`) holds the model resolution, guardrail builder, preflight probe, and execution validation used by both the Phase 6B smoke and Phase 6C real experiments.

Evaluator

Compares the generated output against the expected benchmark output.

Fitness Calculator

Aggregates task-level evaluation results into an overall fitness score.

Tournament Selection

Selects stronger individuals from the population using tournament-based selection.

Mutation

Modifies genome parameters to produce new candidate agents.

Elitism

Preserves the highest-performing individual between generations.

Evolution Loop

The evolutionary loop is:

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

