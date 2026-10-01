# EvoAgent

> Evolutionary Optimization Framework for AI Agent Configurations

EvoAgent is a research-oriented framework that explores whether AI agent configurations can be automatically improved through evolutionary computation.

Instead of manually designing a single agent, EvoAgent represents different agent configurations as genomes, evaluates them against benchmark tasks, and evolves the population through fitness evaluation, tournament selection, mutation, and elitism.

The Review 1 implementation uses a deterministic mock execution environment to validate the evolutionary pipeline. Phase 5 added a clean real AI-agent layer: an `Agent`/`AgentConfig` abstraction and an optional `LLMExecutor` backed by a provider-agnostic OpenAI-compatible client. Phase 6A adds execution guardrails around the real LLM path — per-run call budgets, retries of transient failures, response caching with optional persistence, a per-run timeout override, and provider call statistics — so LLM-backed evolution can be bounded, observable, and safe. Real LLM execution remains optional and is never required by the test suite; the deterministic `MockExecutor` stays the default so experiments remain reproducible.

**Current status (Phase 12):** the authorized Phase 12 OpenCode pilot **completed successfully** on 2026-09-22 (local Ollama only: 3 successful / 0 failed calls, budget 3/5, fitness 0.0 honestly recorded — single-task plumbing proof, not a research result). Further real-LLM research experiments (Phase 8 studies, sweeps, research protocol) require a **new** explicit per-session authorization per batch (`docs/authorization.md`). No cloud or paid API fallback is permitted. Every phase since Review 1 is summarized in `context.md`; the authorization checkpoint is documented in `docs/authorization.md`.

---

## Project Information

| Field | Details |
|---|---|
| Project Type | Minor Project |
| Academic Year | 2026–27 |
| Semester | 7th Semester |
| Program | B.Tech Artificial Intelligence & Machine Learning |
| Subject | AIML401 — Minor Project |
| Current Phase | Phase 12 — Finalization; authorized small pilot COMPLETED (2026-09-22); Phases A/B of the completion cycle done; engineering A1–A14 + experiments E0–E16 pending |
| Review 1 | 22 August 2026 |
| Review 2 | 19 September 2026 |
| Review 3 | 24 October 2026 |

---

# 1. Problem Statement

Modern AI agents often depend heavily on manually selected configurations such as system prompts, planning strategies, reasoning strategies, verification strategies, model parameters, and tool usage policies.

Finding an effective combination of these parameters usually requires manual experimentation.

The problem addressed by EvoAgent is:

> **Can evolutionary optimization automatically discover better AI-agent configurations by evaluating and evolving a population of candidate agents?**

---

# 2. Project Motivation

Traditional AI-agent development generally follows:

```text
Human designs agent
        ↓
Run agent
        ↓
Observe performance
        ↓
Manually modify configuration
        ↓
Run again
```

EvoAgent investigates an alternative:

```text
Generate Population
        ↓
Evaluate Agents
        ↓
Calculate Fitness
        ↓
Select Strong Agents
        ↓
Mutate Configurations
        ↓
Preserve Best Agents
        ↓
Generate Next Population
        ↓
Repeat
```

The long-term goal is to move toward an automated agent optimization system capable of discovering effective agent configurations with minimal manual intervention.

---

# 3. Proposed Solution

EvoAgent represents an AI-agent configuration as a **genome**.

A genome currently contains configurable properties such as:

```text
Agent Genome
│
├── Model
├── System Prompt
├── Planning Strategy
├── Reasoning Strategy
├── Verification Strategy
└── Temperature
```

Multiple genomes form a population.

Each candidate is evaluated against benchmark tasks and receives a fitness score.

The evolutionary engine then uses:

```text
Selection
    +
Mutation
    +
Elitism
```

to produce subsequent generations.

---

# 4. System Architecture

```text
                    ┌─────────────────────┐
                    │   Benchmark Tasks   │
                    └──────────┬──────────┘
                               │
                               ▼
                    ┌─────────────────────┐
                    │     Population      │
                    │    Agent Genomes    │
                    └──────────┬──────────┘
                               │
                               ▼
                    ┌─────────────────────┐
                    │      Executor       │
                    └──────────┬──────────┘
                               │
                               ▼
                    ┌─────────────────────┐
                    │      Evaluator      │
                    └──────────┬──────────┘
                               │
                               ▼
                    ┌─────────────────────┐
                    │   Fitness Scoring   │
                    └──────────┬──────────┘
                               │
                               ▼
                    ┌─────────────────────┐
                    │      Selection      │
                    │     Tournament      │
                    └──────────┬──────────┘
                               │
                               ▼
                    ┌─────────────────────┐
                    │       Mutation      │
                    └──────────┬──────────┘
                               │
                               ▼
                    ┌─────────────────────┐
                    │       Elitism       │
                    └──────────┬──────────┘
                               │
                               ▼
                       Next Generation
```

A more detailed architecture is available in `docs/architecture.md`.

## 4.1 Real AI Agent Layer (Phase 5)

The Phase 5 layer connects the genome/evaluation architecture to a real LLM executor without rewriting the evolutionary engine.

```text
Agent Genome
     ↓
Agent Configuration      (AgentConfig, derived from the genome)
     ↓
Agent                    (id + runnable configuration)
     ↓
Executor
  ├── MockExecutor       (deterministic, default, for tests/reproducibility)
  └── LLMExecutor        (optional real execution via a pluggable LLMClient)
              ↓
          LLM output
              ↓
          Evaluator
              ↓
          Fitness
```

Key components:

- `Agent` / `AgentConfig` — a runnable agent and its concrete configuration, both derived from an evolved genome.
- `LLMClient` — provider abstraction for completions.
- `OpenAICompatibleClient` — standard-library HTTP client for any OpenAI-compatible endpoint (local free providers such as Ollama by default; a remote provider only if configured). No API key is ever hard-coded; keys are read from environment variables only.
- `LLMExecutor` — implements the existing `AgentExecutor` interface, so the evolution engine and evaluator work unchanged.
- `ExperimentConfig.executor_name` — switches between `"mock"` (default) and `"llm"`.

Real LLM execution is entirely optional. The default experiment, the deterministic tests, and reproducibility all use `MockExecutor`.

## 4.2 Execution Infrastructure (Phase 6A)

Phase 6A layers safe, observable guardrails around the real LLM path without changing the `LLMClient` interface or the evolution engine. `LLMExecutor` optionally wraps its client in three stacking layers:

```text
LLMExecutor.client
      ↓
RetryingLLMClient     (transient failures retried; permanent errors surfaced)
      ↓
CachingLLMClient      (identical calls served from cache; failures never cached)
      ↓
BudgetedLLMClient     (strict per-run call budget, checked before provider calls)
      ↓
OpenAICompatibleClient (raw provider call)
```

Guardrails are configured through `LLMExecutionConfig`, nested on `ExperimentConfig.llm`:

- `max_calls` — hard cap on provider calls per run (default unlimited).
- `max_retries` / `retry_delay_seconds` — retry policy for transient failures (rate limits 408/429, server errors 5xx, and connection failures).
- `use_cache` / `cache_path` — repeat-call cache with optional JSON write-through persistence.
- `timeout_seconds` — per-run override of the provider timeout.

`LLMExecutor.execution_stats()` reports successful/failed provider calls, retries, cache hits/misses, and budget consumption, making real runs bounded and observable. Phase 6A stops short of running evolution experiments against a real LLM; that is Phase 6B/6C.

## 4.3 Real-LLM Smoke Experiment (Phase 6B)

Phase 6B adds a small, self-contained smoke experiment that proves the full real-LLM evolutionary pipeline works end-to-end: provider → LLMClient → LLMExecutor → Agent → tasks → Evaluator → Fitness → EvolutionEngine → next generation → persisted results.

```text
python -m evoagent.smoke          # requires provider env vars
python -m evoagent.smoke --help   # list options
```

Environment variables:

```text
EVOAGENT_LLM_MODEL=llama3.1           # model served by the provider
EVOAGENT_LLM_BASE_URL=http://...      # provider endpoint (default: http://localhost:11434/v1)
EVOAGENT_LLM_API_KEY=...              # optional, for cloud providers
```

Smoke defaults: `population_size=3`, `generations=2`, seed `42`, 2 tasks (`benchmarks/smoke_llm_tasks.yaml`), safe guardrails (`max_calls` = pop×tasks×gens + probe + headroom, `max_retries=2`, `use_cache=True`, `timeout_seconds=60`).

Safety sequence: a preflight probe executes before evolution. If the provider is unreachable or the model is unsupported, the run aborts immediately with `SmokeExperimentError` before any evolutionary cost is incurred. After the run, `budget_exhausted` or `failed_calls > 0` also raises `SmokeExperimentError` and the result is not persisted as a success.

Results are persisted at `results/smoke_llm_result.json` with metadata: provider configuration, guardrails, execution statistics, and fitness progression. The fixed seed controls only evolutionary randomness; LLM outputs are non-deterministic, so identical fitness values across runs are not expected.

The smoke experiment is entirely opt-in. The default `python -m evoagent` remains Review 1 (MockExecutor, byte-for-byte identical JSON, zero external calls).

## 4.4 First Real-LLM Evolution Experiment (Phase 6C)

Phase 6C provides the first genuine, cost-controlled real-LLM evolutionary experiment. It uses the same real pipeline as the smoke experiment (provider → LLMClient → LLMExecutor → Agent → tasks → Evaluator → Fitness → EvolutionEngine → selection/mutation/elitism → next generation) at a slightly larger population (default `5`), and records the best genome of every generation. The result artifact `results/real_llm_result.json` records **cache-only** execution (`successful_calls: 0`, `cache_hits: 21`, `budget_used_calls: 0`), so it does not evidence a live provider run; a genuine Phase 6C live run remains **UNPERFORMED** (a separate authorized Phase 12 pilot did complete — see §16 and `docs/experiment.md`). See sections 4.9 and 12C.

```text
python -m evoagent.real_llm           # requires provider env vars
python -m evoagent.real_llm --help    # list options
```

Defaults: `population_size=5`, `generations=2`, seed `42`, 2 tasks (the existing `benchmarks/smoke_llm_tasks.yaml`), initial temperatures constrained to `0.0–0.4` (lower for more stable, more reproducible outputs), Phase 6A guardrails (`max_calls` = pop×tasks×gens + probe + headroom, `max_retries=2`, `use_cache=True`, `timeout_seconds=60`), and `record_best_genomes=True`.

Purpose and honest scope (per the experiment's own metadata):

- Proves real LLM responses flow through evaluation, fitness, selection, mutation, elitism, next-generation evaluation, and persistence — with actual call/cache/budget statistics.
- Does **not** claim improvement: with an exact-match evaluator and a tiny task set, a single small run is not evidence that LLM evolution outperforms any baseline.
- LLM nondeterminism means a fixed seed does **not** make the experiment fully reproducible; results always record this explicitly and never persist API secrets.

Output: `results/real_llm_result.json` with provider/model, configuration (population, generations, mutation, selection, elitism, seed, temperature range), guardrails, execution statistics, fitness progression, a generation-0 vs. final comparison, and the best genome of every generation.

## 4.5 Realistic Benchmark Foundation (Phase 7A)

The recorded Phase 6C artifact (population 5, cache-only; see `results/real_llm_result.json`) reached fitness 1.00 from generation 0 because the two-task smoke benchmark is too easy: every recorded agent scored full marks immediately, so the benchmark cannot distinguish agent configurations or reward evolution.

Phase 7A addresses that with an additive, version-controlled research benchmark (`benchmarks/research_tasks.yaml`): 18 tasks across six categories, each task scored by an explicit, deterministic contract (no LLM-as-a-judge, no network):

- **instruction_following** (3)– outputs must satisfy explicit constraints; partial credit per satisfied constraint.
- **reasoning** (3) – short multi-step problems; the verifiable final answer is scored exactly (step quality is not machine-checked).
- **structured_output** (3) – output must be valid JSON with expected keys; partial credit per matched key/value.
- **verification** (3) – identify/classify an error, or judge a claimed fix; scored by accepted answer or a required verdict token.
- **planning** (3) – identify the correct step/order; scored by accepted answer.
- **code_reasoning** (3) – predict Python output; scored by accepted answer with formatting tolerance.

Difficulty is deliberately mixed (1 = easy, 2 = medium, 3 = harder; six tasks each). `results/review1_result.json` and the Review 1 five-task benchmark remain frozen and byte-for-byte unchanged; the research benchmark is additive and used by later-phase research experiments. The benchmark only provides *measurable fitness variation*; it does **not** by itself claim any evolutionary improvement — that requires Phase 8 experiments.

## 4.6 Code / AI-Agent Capability Benchmark (Phase 7B)

Phase 7B extends the research layer with a controlled, additive code-capability benchmark (`benchmarks/code_ai_tasks.yaml`): **10 tasks across 8 categories** — code tracing, bug identification, bug-fix reasoning, algorithm selection, complexity analysis, test-case generation, constraint-aware design, and code verification — so different agent configurations (planning, reasoning, verification, temperature) can plausibly produce different outcomes for Phase 8 research.

The tasks are small, deterministic, self-contained, offline, and cheap for a small LLM. They are scored exclusively with the existing deterministic `TaskScoring` modes (`accepted`, `contains`, `json_keys`) with partial credit where multiple criteria are independently verifiable — no semantic similarity, no LLM-as-a-judge, no network. Arbitrary code execution is intentionally excluded: evaluating model-generated code by running it would require a sandbox (out of scope) and is unnecessary when tasks are authored to be verifiable by their explicitly specified properties instead. This is a capability probe, not a repository-level (SWE-bench-style) coding benchmark. It is strategy-neutral and does not claim evolutionary improvement. All tasks are tagged `code_ai` + category.

## 4.7 Read-Only Dashboard and API (Phase 11)

Phase 11 adds a read-only localhost dashboard and API for inspecting result artifacts without modifying them:

- `src/evoagent/dashboard/result_loader.py` — bounded, validated, read-only JSON result loader (path-safe, size-limited).
- `src/evoagent/dashboard/registry.py` — read-only registry of experiment artifacts.
- `src/evoagent/dashboard/api_server.py` — lightweight stdlib HTTP API (`http.server` only), GET-only, endpoints `/health`, `/experiments`, `/experiments/{id}`, `/experiments/{id}/summary`. No auth, no database, no cloud, no writes.
- `src/evoagent/dashboard/static/` — static frontend that renders only verified fields; unavailable/incomplete fields are labeled honestly.

Start with `python -m evoagent.dashboard.api_server` (local dev only).

## 4.8 Repository-Level Diagnosis/Patch Scaffolding (Phase 10)

`src/evoagent/repo/` provides bounded scaffolding for diagnosing repository tasks and representing safe patches (`inspector`, `diagnosis`, `patch`, `patch_evaluator`, `execution` with an allowlist, `workflow`). It is scaffolded and tested with deterministic fakes; it does not execute arbitrary generated code and no repository-level benchmark is yet live.

## 4.9 Real-LLM Execution Status and Authorization (Phase 12)

Real-LLM execution does not start without explicit per-session user authorization (`docs/authorization.md`). Facts:

- `results/real_llm_result.json` and `results/smoke_llm_result.json` record cache-only execution statistics (`successful_calls: 0`); they are **not** evidence of a live provider run and must not be presented as one.
- `results/research_result.json` is the one genuinely-executed real-LLM artifact (54 successful calls, `oc/big-pickle` @ `http://127.0.0.1:20128/v1`, population 2, single run); it is retained as historical evidence only.
- The Phase 12 stage-2 pilot was stopped before any call; the exact reason is preserved verbatim in `results/phase12_stage2_pilot/result.json` (`security_classifier_denied_execution_authorization_not_established`).
- No cloud or paid API fallback is permitted; only a local provider (Ollama) may be used.

---

# 5. Evolutionary Pipeline

The current evolutionary loop is:

```text
Initialize Population
        ↓
Execute Benchmark Tasks
        ↓
Evaluate Outputs
        ↓
Calculate Individual Fitness
        ↓
Tournament Selection
        ↓
Mutation
        ↓
Elitism
        ↓
Create Next Generation
        ↓
Repeat
```

## 5.1 Population Initialization

A population of candidate agent genomes is generated using a reproducible random seed.

Current Review 1 configuration:

```text
Population size = 10
Random seed     = 42
```

## 5.2 Execution

Each genome is evaluated against the benchmark tasks.

The Review 1 implementation uses a deterministic `MockExecutor`.

This allows the evolutionary architecture to be tested without requiring external LLM APIs.

## 5.3 Evaluation

The generated output is compared against the expected benchmark output.

A successful solution receives a higher evaluation score.

## 5.4 Fitness Calculation

Task-level evaluation results are aggregated into an overall fitness value.

Fitness is normalized between:

```text
0.0 ─────────────── 1.0
```

where `0.0` represents poor performance and `1.0` represents maximum performance.

## 5.5 Tournament Selection

Tournament selection chooses candidate agents by comparing randomly selected individuals.

Higher-fitness agents have a greater chance of being selected as parents.

## 5.6 Mutation

Mutation modifies genome properties to introduce variation into the population.

This allows the evolutionary process to explore different agent configurations.

## 5.7 Elitism

The highest-performing individual is preserved unchanged between generations.

Current configuration:

```text
Elite count = 1
```

This prevents the best solution discovered so far from being lost through mutation.

---

# 6. Current Implementation — Review 1

The Review 1 implementation focuses on validating the core evolutionary optimization pipeline.

### Implemented

- [x] Agent genome representation
- [x] Population generation
- [x] Benchmark task system
- [x] Mock agent executor
- [x] Output evaluator
- [x] Fitness calculation
- [x] Tournament selection
- [x] Genome mutation
- [x] Elitism
- [x] Evolution engine
- [x] Experiment configuration
- [x] Experiment runner
- [x] Reproducible experiments
- [x] JSON result generation
- [x] Fitness visualization
- [x] Automated tests
- [x] Architecture documentation
- [x] Experiment documentation

---

# 7. Review 1 Experiment

| Parameter | Value |
|---|---:|
| Population size | 10 |
| Benchmark tasks | 5 |
| Generations | 5 |
| Mutation rate | 0.2 |
| Tournament size | 3 |
| Elite count | 1 |
| Random seed | 42 |

The experiment is intentionally small because Review 1 focuses on validating the architecture and evolutionary mechanism.

---

# 8. Experimental Results

The latest Review 1 experiment produced:

| Generation | Best Fitness | Average Fitness |
|---:|---:|---:|
| 0 | 0.80 | 0.16 |
| 1 | 0.80 | 0.24 |
| 2 | 1.00 | 0.42 |
| 3 | 1.00 | 0.70 |
| 4 | 1.00 | 0.80 |

### Best Fitness

```text
0.80 → 0.80 → 1.00 → 1.00 → 1.00
```

### Average Fitness

```text
0.16 → 0.24 → 0.42 → 0.70 → 0.80
```

The best fitness reached `1.00` by Generation 2 and was preserved through subsequent generations.

The average population fitness increased from `0.16` to `0.80`.

The complete experiment result is stored at:

```text
results/review1_result.json
```

The fitness progression visualization is stored at:

```text
results/fitness_progression.png
```

---

# 9. Project Structure

```text
evoagent/
│
├── benchmarks/
│   ├── code_ai_tasks.yaml
│   ├── research_tasks.yaml
│   ├── review1_tasks.yaml
│   └── smoke_llm_tasks.yaml
│
├── docs/
│   ├── architecture.md
│   ├── authorization.md
│   ├── experiment.md
│   ├── review1_demo.md
│   └── review1_evidence.md
│
├── results/
│   ├── review1_result.json
│   ├── real_llm_result.json
│   ├── smoke_llm_result.json
│   ├── research_result.json
│   ├── phase12_stage2_pilot/
│   ├── phase12_opencode_pilot/           # written only after explicit authorization
│   └── fitness_progression.png
│
├── scripts/
│   └── plot_review1_results.py
│
├── src/
│   └── evoagent/
│       ├── agents/
│       │   ├── agent.py
│       │   ├── executor.py
│       │   ├── genome.py
│       │   ├── llm_executor.py
│       │   ├── mock_executor.py
│       │   └── prompts.py
│       ├── llm/
│       │   ├── budget.py
│       │   ├── cache.py
│       │   ├── client.py
│       │   ├── config.py
│       │   ├── retry.py
│       │   └── __init__.py
│       ├── benchmarks/
│       ├── evaluation/
│       ├── evolution/
│       ├── experiments/
│       │   ├── config.py
│       │   ├── pilot.py            # Phase 12 authorized small pilot (entry point)
│       │   ├── phase8_runner.py
│       │   ├── real_llm.py
│       │   ├── research.py
│       │   ├── research_metrics.py
│       │   ├── runner.py
│       │   ├── runner_support.py
│       │   └── smoke.py
│       ├── dashboard/
│       │   ├── api_server.py
│       │   ├── registry.py
│       │   ├── result_loader.py
│       │   └── static/
│       ├── repo/                  # Phase 10 scaffolding (allowlisted; no arbitrary execution)
│       ├── real_llm.py
│       └── smoke.py

├── tests/
│   ├── agents/
│   ├── benchmarks/
│   ├── evaluation/
│   ├── evolution/
│   ├── llm/
│   └── experiments/
│
├── .gitignore
├── context.md
├── pyproject.toml
├── README.md
└── WORKLOG.md
```

---

# 10. Installation

## Requirements

- Python 3.12+
- Git
- Virtual environment support

Clone the repository:

```bash
git clone <repository-url>
cd evoagent
```

Create a virtual environment:

```bash
python3 -m venv .venv
```

Activate it on Linux/macOS:

```bash
source .venv/bin/activate
```

On Windows:

```powershell
.venv\Scripts\activate
```

Install the project:

```bash
pip install -e .
```

---

# 11. Running Tests

The project uses `pytest`.

```bash
pytest -q
```

Current status:

```text
348 passed
1 error (pre-existing, documented) collecting tests/repo/test_evaluation.py
```

> Run as `pytest -q --ignore=tests/repo/test_evaluation.py` to obtain the 348 passing tests. The single collection error is pre-existing: `tests/repo/test_evaluation.py` collides with `tests/evaluation/test_evaluation.py` on module basename `test_evaluation` (import-file mismatch). Earlier README versions quoted the historical counts (251, then 310/319/329/336); always verify by running the suite.

The test suite validates genome behavior, population generation, benchmark loading, execution, evaluation, fitness calculation, selection, mutation, elitism, the evolution engine, the experiment runner, the agent abstraction, the real LLM executor layer, Phase 6A execution guardrails (cache, budget, retry, statistics), Phase 6B smoke experiment behavior, Phase 6C real-LLM experiment wiring (best-genome recording, temperature-configured populations, no-secret metadata), Phase 7A benchmark foundation (schema, all six categories, deterministic scoring modes, partial credit, benchmark integrity, Review 1 regression), Phase 7B code-capability benchmark (10 tasks / 8 categories, `code_ai` tags, deterministic discrimination, partial-credit and malformed-output scoring, cross-benchmark id integrity, Review 1 regression), Phases 9–11 (mutation strategies, diversity metric, repository scaffolding, dashboard/API), and the Phase 12 stage-2 pilot + OpenCode pilot entry point — all using deterministic fakes/stubs, with no external API calls.

---

# 12. Running the Evolution Experiment

```bash
python -m evoagent
```

Expected Review 1 output:

```text
EvoAgent — Review 1 Evolution Experiment
================================================

Population:  10
Tasks:       5
Generations: 5
Mutation:    0.2
Tournament:  3
Seed:        42

Generation 0: best=0.80, average=0.16
Generation 1: best=0.80, average=0.24
Generation 2: best=1.00, average=0.42
Generation 3: best=1.00, average=0.70
Generation 4: best=1.00, average=0.80

Best fitness achieved: 1.00

Results saved to results/review1_result.json
```

---

# 12B. Running the Real-LLM Smoke Experiment

Requires a running LLM provider (e.g. Ollama) and environment variables:

```bash
export EVOAGENT_LLM_MODEL=llama3.1
export EVOAGENT_LLM_BASE_URL=http://localhost:11434/v1

python -m evoagent.smoke
```

With options:

```bash
python -m evoagent.smoke \
  --population-size 3 \
  --generations 2 \
  --seed 42 \
  --output results/smoke_llm_result.json \
  --verbose
```

Expected output:

```text
EvoAgent — Real-LLM Smoke Experiment
Preflight probe OK (model=llama3.1)
Running smoke experiment: 3 agents × 2 tasks × 2 generations
  Generation 0: best=0.00, avg=0.00
  Generation 1: best=0.00, avg=0.00
Smoke result saved to results/smoke_llm_result.json
```

Fitness values will vary depending on the provider and model. The smoke experiment confirms that the full evolutionary pipeline works end-to-end with a real LLM.

---

# 12C. Running the First Real-LLM Evolution Experiment

Requires a running LLM provider and environment variables:

```bash
export EVOAGENT_LLM_MODEL=llama3.1
export EVOAGENT_LLM_BASE_URL=http://localhost:11434/v1

python -m evoagent.real_llm
```

With options:

```bash
python -m evoagent.real_llm \
  --population-size 5 \
  --generations 2 \
  --seed 42 \
  --temperature-max 0.4 \
  --output results/real_llm_result.json \
  --verbose
```

Representative output (the recorded artifact is `results/real_llm_result.json`, cache-only — `successful_calls: 0`, `cache_hits: 21`; it does not evidence a live provider run). Values will vary with provider and model and a live, authorized re-run.

```text
EvoAgent — Real-LLM Evolution Experiment
================================================

Provider:   LLMExecutor
Model:      qwen2.5:1.5b
Population: 5
Tasks:      2
Generations:2
Seed:       42
Initial T:  0.0 - 0.4

Generation 0: best=1.00, average=1.00
Generation 1: best=1.00, average=1.00

Best fitness achieved: 1.00

Generation comparison:
  Generation 0:   best=1.00, avg=1.00
  Final generation: best=1.00, avg=1.00

Results saved to results/real_llm_result.json
```

The experiment persists the best genome of every generation and explicit call/cache/budget statistics to `results/real_llm_result.json`. The recorded artifact shows the initial population already scored full marks on both tasks, so the benchmark showed no fitness range to improve. The artifact's execution statistics are cache-only; **no live provider run is evidenced and no live run may start without explicit user authorization**.

---

# 13. Generating the Fitness Chart

```bash
python scripts/plot_review1_results.py
```

Output:

```text
results/fitness_progression.png
```

The chart displays best fitness and average population fitness by generation.

---

# 14. Reproducibility

The Review 1 experiment uses:

```text
Random seed = 42
```

Using a fixed seed makes the experiment reproducible and allows results to be compared across code changes.

The experiment configuration is defined in:

```text
src/evoagent/experiments/config.py
```

---

# 15. Testing Philosophy

The evolutionary system is divided into independently testable components:

```text
Genome
   ↓
Population
   ↓
Executor
   ↓
Evaluator
   ↓
Fitness
   ↓
Selection
   ↓
Mutation
   ↓
Evolution Engine
```

Each layer has corresponding automated tests.

---

# 16. Current Limitations

### Mock Execution Environment

The default experiment and the deterministic test suite use the simulated `MockExecutor`. The real LLM executor layer is implemented and tested with fakes. The recorded Phase 6C/6B artifacts are **cache-only** (`successful_calls: 0`); no genuine live-provider Phase 6B/6C run is evidenced. A separate authorized Phase 12 OpenCode pilot **did complete** against local Ollama (2026-09-22: 3 successful / 0 failed calls, fitness 0.0) — it validates the authorization + guardrail + executor path, not evolutionary improvement. Further real-LLM research runs require a new per-session authorization (`docs/authorization.md`). The default experiment and `pytest` still make no external LLM calls.

### Real LLM Research Experiments — pending per-batch authorization

Phase 6B (smoke) and Phase 6C (first real experiment) implement the full provider-backed experiment path with safe guardrails, preflight probing, failure handling, best-genome recording, and metadata persistence. However, `results/real_llm_result.json` records `successful_calls: 0`, `cache_hits: 21` and `results/smoke_llm_result.json` records `successful_calls: 0`, `cache_hits: 13` — both are cache-only and do **not** evidence live provider runs. The authorized Phase 12 pilot (2026-09-22) completed on local Ollama but is a single-task, one-generation plumbing proof. Multi-generation research experiments (matrix E0–E16 in `docs/experiment.md`) remain **UNPERFORMED** pending engineering items A1–A14 and fresh per-batch authorization; no cloud or paid API fallback is permitted. Phase 6B smoke has not been validated against a live provider.

### Small Benchmark

The frozen Review 1 experiment retains its original five synthetic tasks. Phase 7A adds an 18-task research benchmark (`benchmarks/research_tasks.yaml`) across six categories, and Phase 7B adds a 10-task Code/AI-capability benchmark (`benchmarks/code_ai_tasks.yaml`) across eight code-oriented categories — both with deterministic, partial-credit scoring, designed for research fitness variation rather than as a measure of real software-engineering skill.

### Small Population

The experiment uses a population of ten agents.

### Simplified Fitness

Fitness is currently based on benchmark output correctness rather than a comprehensive software-engineering quality metric.

### Limited Genome

The current genome contains a relatively small set of agent configuration parameters.

### No Real Codebase Interaction

The current system does not yet modify, execute, debug, or evaluate real software repositories. Phase 7B deliberately benchmarks *code capabilities* (tracing, bugs, complexity, design, verification) on small self-contained tasks without repository access or arbitrary code execution; working on real repositories remains future work.

These limitations are intentional because Review 1 focuses on establishing the evolutionary foundation.

---

# 17. Future Development

## Review 2

Status:

- [x] Real AI agent layer (`Agent`, `AgentConfig`, `LLMExecutor`, `LLMClient`)
- [x] Real LLM execution infrastructure (Phase 6A: call budget, retries, caching, timeout override, statistics)
- [x] Real-LLM smoke experiment (Phase 6B: config, safety probe, validation, metadata persistence) — path implemented; artifact `results/smoke_llm_result.json` is cache-only (`successful_calls: 0`); live validation pending
- [x] First real-LLM evolution experiment (Phase 6C: config, best-genome recording, temperature-bounded population, comparison, no-secret metadata) — path implemented; artifact `results/real_llm_result.json` is cache-only (`successful_calls: 0`, `cache_hits: 21`); live execution pending authorization
- [x] Realistic benchmark foundation (Phase 7A: 18 tasks / 6 categories, deterministic partial-credit scoring, additive, Review 1 frozen)
- [x] Code / AI-agent capability benchmark (Phase 7B: 10 tasks / 8 code-capability categories, `code_ai` tags, deterministic scoring without code execution, additive, Review 1 frozen)

Still in progress / potential development areas:

- Phase 6B/6C live-provider execution — UNPERFORMED (artifacts cache-only); the Phase 12 OpenCode pilot completed 2026-09-22 as a separate authorized run; further live runs need fresh per-batch authorization (`docs/authorization.md`).
- Phase 8 statistical experiments on the research and capability benchmarks — UNPERFORMED (planned as E0–E16, `docs/experiment.md`); E13 (robustness) is EXECUTED / COMPLETED (`docs/authorization.md` §19, 2026-09-29 in-session confirmation, target genome clarified 2026-09-29; 55/57 calls, 0 failed; `R = 0.9358`, descriptive k=3); E14 (gene ablation) is EXECUTED / COMPLETED (§20, 2026-09-29 in-session confirmation; 5/5 arms, 240/495 calls, 0 failed; descriptive only); E12 (efficiency analysis) is EXECUTED / COMPLETED (analysis-only, 2026-09-29, 0 new calls; `results/final/e12_efficiency/result.json`); E15 (10-generation) is EXECUTED / COMPLETED (`docs/authorization.md` §21, 2026-09-29 in-session confirmation; 84/243 calls, 0 failed; best 0.8333, descriptive single run; `results/final/e15_ten_gen/result.json`)
- Engineering items A1–A14 (crossover, LLM-guided mutation, diversity preservation, lineage, failure analysis, robustness, latency/token/cost metrics, random-search baseline, ablation, 10-gen) — see `docs/architecture.md` status labels for each item; diversity preservation is now IMPLEMENTED + TESTED (2026-09-28, offline) but EMPIRICALLY UNVERIFIED, so experiment E8 remains BLOCKED / UNPERFORMED pending a fresh authorization
- Code execution sandbox (for any future authored-code execution; not required by Phase 7B)
- More sophisticated fitness functions
- Multiple agent architectures
- Experiment comparison
- Mutation strategies for prompts and tools

## Review 3

Potential development areas:

- Real software-engineering benchmarks
- Repository-level tasks
- Automated debugging
- Agent-generated code patches
- Multi-objective fitness
- Advanced evolutionary strategies
- Experiment analysis
- Performance comparison against baseline agents

## Long-Term Goal

The long-term vision is:

```text
                Candidate Agents
                       │
                       ▼
                Automated Testing
                       │
                       ▼
                 Fitness Analysis
                       │
                       ▼
              Evolutionary Search
                       │
                       ▼
              Improved AI Agents
                       │
                       ▼
              Repeat Automatically
```

The ultimate objective is to investigate whether AI agents can systematically improve through automated evolutionary search.

---

# 18. Research Direction

EvoAgent combines concepts from:

- Evolutionary algorithms
- Genetic algorithms
- Population-based optimization
- AI agents
- Agent configuration optimization
- Benchmark-driven evaluation
- Automated experimentation

The research direction is centered on **automated agent optimization**.

---

# 19. Review 1 Deliverables

```text
✓ Working evolutionary engine
✓ Agent genome representation
✓ Population initialization
✓ Benchmark system
✓ Mock execution
✓ Fitness evaluation
✓ Tournament selection
✓ Mutation
✓ Elitism
✓ Experiment runner
✓ Reproducible results
✓ Automated test suite
✓ Fitness visualization
✓ Architecture documentation
✓ Experiment documentation
```

---

# 20. Development Status

## Review 1 — Core Evolutionary Framework

**Status: COMPLETE**

```text
Repository Setup             ████████████████████ 100%
Core Architecture            ████████████████████ 100%
Agent Genome                 ████████████████████ 100%
Benchmark System             ████████████████████ 100%
Evaluation                   ████████████████████ 100%
Evolution Engine             ████████████████████ 100%
Mutation                     ████████████████████ 100%
Selection                    ████████████████████ 100%
Elitism                      ████████████████████ 100%
Experiment Runner            ████████████████████ 100%
Testing                      ████████████████████ 100%
Experiment Evidence          ████████████████████ 100%
Documentation                ████████████████████ 100%
```

## Phase 5 — Real AI Agent Layer

**Status: BASELINE COMPLETE** (Review 2)

```text
Agent abstraction           ████████████████████ 100%
Agent configuration         ████████████████████ 100%
Prompt/system handling      ████████████████████ 100%
Executor abstraction        ████████████████████ 100%
MockExecutor compatibility  ████████████████████ 100%
LLMExecutor                 ████████████████████ 100%
Provider/client abstraction ████████████████████ 100%
Env-driven configuration    ████████████████████ 100%
Evaluator compatibility     ████████████████████ 100%
Tests                       ████████████████████ 100%
Documentation               ████████████████████ 100%

NOT YET IMPLEMENTED:
Repository-level agents (Phase 10)          ░░░░░░░░░░ 0%  (diagnosis/patch scaffolding VERIFIED; benchmark live usage pending)
Dashboard (Phase 11)                        ████████████████████ 100%  (read-only API + static frontend VERIFIED)
Final research experiments (Phase 12)       ██░░░░░░░░ ~15%  (pilot COMPLETED; engineering A1–A14 + experiments E0–E16 pending per-batch authorization)
```

## Phase 6A — Real LLM Evolution Infrastructure

**Status: GUARDRAIL LAYER IMPLEMENTED; PHASE 6B/6C LIVE RUNS UNPERFORMED (artifacts cache-only); PILOT PATH VALIDATED VIA AUTHORIZED PHASE 12 RUN (2026-09-22)** (Review 2)

```text
LLMExecutionConfig guardrails      ████████████████████ 100%
RetryingLLMClient                  ████████████████████ 100%
CachingLLMClient + LLMCache        ████████████████████ 100%
BudgetedLLMClient + ExecutionBudget ████████████████████ 100%
Retryable error classification     ████████████████████ 100%
Executor composition + stats       ████████████████████ 100%
Experiment config wiring           ████████████████████ 100%
Tests                              ████████████████████ 100%
Documentation                      ████████████████████ 100%

Phase 6B — Smoke Experiment:
Smoke config + metadata            ████████████████████ 100%
Preflight provider probe           ████████████████████ 100%
Post-run validation                ████████████████████ 100%
CLI entry (python -m evoagent.smoke) ████████████████████ 100%
Network-free tests                 ████████████████████ 100%

Phase 6C — First Real-LLM Experiment:
Experiment config + CLI (python -m evoagent.real_llm) ████████████████████ 100%
Best-genome recording (engine opt-in) ████████████████████ 100%
Temperature-bounded initial population ████████████████████ 100%
Generation comparison + metadata    ████████████████████ 100%
No-secret metadata                  ████████████████████ 100%
Network-free tests                  ████████████████████ 100%
Genuine live real-LLM execution (Phase 6C path) ░░░░░░░░░░ 0%  (result artifact is cache-only; Phase 6C live run UNPERFORMED. A separate authorized Phase 12 pilot completed on the same local Ollama provider. Checkpoints documented in docs/authorization.md)

NOT YET IMPLEMENTED:
Phase 6B smoke validation (live)    ░░░░░░░░░░ 0%  (UNPERFORMED; pending fresh per-batch authorization)
```

## Phase 7A — Realistic Benchmark Foundation

**Status: COMPLETE** (Review 2)

```text
Research benchmark (18 tasks / 6 categories) ████████████████████ 100%
Mixed difficulty (1 easy / 2 medium / 3 harder) ████████████████████ 100%
Deterministic scoring contract (task schema) ████████████████████ 100%
Evaluator modes (exact/accepted/contains/json) ████████████████████ 100%
Partial-credit scoring                 ████████████████████ 100%
Benchmark integrity checks + duplicate ids ████████████████████ 100%
Network-free tests                     ████████████████████ 100%
Documentation                          ████████████████████ 100%

NOT YET IMPLEMENTED:
Phase 8 statistical experiments on the benchmark ░░░░░░░░░░ 0%
```

## Phase 7B — Code / AI-Agent Capability Benchmark

**Status: COMPLETE** (Review 2)

```text
Capability tasks (10 tasks / 8 categories) ████████████████████ 100%
Code tracing + bug identification           ████████████████████ 100%
Bug-fix reasoning + algorithm selection    ████████████████████ 100%
Complexity analysis + test-case generation  ████████████████████ 100%
Constraint-aware design + code verification ████████████████████ 100%
`code_ai` tags + additive benchmark file    ████████████████████ 100%
No code execution / no sandbox / offline    ████████████████████ 100%
Deterministic partial-credit scoring        ████████████████████ 100%
Network-free tests + Review 1 regression    ████████████████████ 100%
Documentation                              ████████████████████ 100%

NOT YET IMPLEMENTED:
Phase 8 statistical experiments             ░░░░░░░░░░ 0%
```

---

# 21. Project Team

**Team Size:** 3

Team member details and division of responsibility are maintained separately for academic submission requirements.

---

# 22. License

This project is currently developed as an academic minor project.

---

## Status

**EvoAgent — Review 1 Complete; Phases 5, 6A (guardrails), 7A, 7B, 9, 10, 11 VERIFIED; Phase 12 authorized pilot COMPLETED (2026-09-22); completion-cycle Phases A/B done; engineering A1–A14 + experiments E0–E16 pending per-batch authorization**

The implementation establishes a reproducible evolutionary optimization framework and demonstrates population-level fitness improvement across multiple generations. A real AI-agent layer is available for optional LLM-backed execution; Phase 6A adds the guardrails (budget, retry, cache, timeout, statistics) needed to run that execution safely and observably. Phases 6B/6C implement the smoke and first real-LLM experiment paths end-to-end, but their recorded result artifacts are **cache-only** (`successful_calls: 0`) — no genuine live-provider Phase 6B/6C run is evidenced. The authorized Phase 12 OpenCode pilot (2026-09-22) **completed** against local Ollama with 3 successful / 0 failed calls and honestly recorded fitness 0.0 (single-task, one-generation plumbing proof — not a research result). Phase 7A adds an 18-task deterministic research benchmark, and Phase 7B adds a 10-task Code/AI-Agent capability benchmark that exercises code-oriented capabilities without executing any code. No completed artifact is presented as evidence of evolutionary improvement over any baseline; available artifacts do not establish a research conclusion that evolution improves performance. Phase 8 validates the real-LLM execution infrastructure but its artifacts are infrastructure-only. The current goal is to implement engineering items A1–A14 and execute experiment matrix E0–E16 (`docs/experiment.md`), each batch under a fresh per-session authorization per `docs/authorization.md`.
