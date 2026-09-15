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
- `LLMError` — raised on provider failures and invalid responses; `LLMExecutor` converts it into an `AgentExecutionResult` with `success=False` so evolution can continue.

Environment variables:

```text
EVOAGENT_LLM_BASE_URL    (default: http://localhost:11434/v1)
EVOAGENT_API_KEY         (optional; also EVOAGENT_LLM_API_KEY / OPENAI_API_KEY)
EVOAGENT_LLM_TIMEOUT     (default: 60.0)
EVOAGENT_LLM_MAX_TOKENS  (default: 512)
```

No API key is ever hard-coded.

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

