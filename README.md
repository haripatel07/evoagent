# EvoAgent

> Evolutionary Optimization Framework for AI Agent Configurations

EvoAgent is a research-oriented framework that explores whether AI agent configurations can be automatically improved through evolutionary computation.

Instead of manually designing a single agent, EvoAgent represents different agent configurations as genomes, evaluates them against benchmark tasks, and evolves the population through fitness evaluation, tournament selection, mutation, and elitism.

The current Review 1 implementation uses a deterministic mock execution environment to validate the evolutionary pipeline before integrating more realistic AI-agent execution and software-engineering tasks.

---

## Project Information

| Field | Details |
|---|---|
| Project Type | Minor Project |
| Academic Year | 2026–27 |
| Semester | 7th Semester |
| Program | B.Tech Artificial Intelligence & Machine Learning |
| Subject | AIML401 — Minor Project |
| Current Phase | Review 1 |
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
│   └── review1_tasks.yaml
│
├── docs/
│   ├── architecture.md
│   └── experiment.md
│
├── results/
│   ├── review1_result.json
│   └── fitness_progression.png
│
├── scripts/
│   └── plot_review1_results.py
│
├── src/
│   └── evoagent/
│       ├── agents/
│       ├── benchmarks/
│       ├── evaluation/
│       ├── evolution/
│       └── experiments/
│
├── tests/
│   ├── agents/
│   ├── benchmarks/
│   ├── evaluation/
│   ├── evolution/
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

Current Review 1 status:

```text
61 passed
```

The test suite validates genome behavior, population generation, benchmark loading, execution, evaluation, fitness calculation, selection, mutation, elitism, the evolution engine, and the experiment runner.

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

The current executor is deterministic and simulated. No real LLM is being used during the Review 1 experiment.

### Small Benchmark

Only five benchmark tasks are currently used.

### Small Population

The experiment uses a population of ten agents.

### Simplified Fitness

Fitness is currently based on benchmark output correctness rather than a comprehensive software-engineering quality metric.

### Limited Genome

The current genome contains a relatively small set of agent configuration parameters.

### No Real Codebase Interaction

The current system does not yet modify, execute, debug, or evaluate real software repositories.

These limitations are intentional because Review 1 focuses on establishing the evolutionary foundation.

---

# 17. Future Development

## Review 2

Potential development areas:

- Real LLM-backed agents
- Larger benchmark suite
- Code-generation tasks
- Code execution sandbox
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

---

# 21. Project Team

**Team Size:** 3

Team member details and division of responsibility are maintained separately for academic submission requirements.

---

# 22. License

This project is currently developed as an academic minor project.

---

## Status

**EvoAgent — Review 1 Complete**

The current implementation establishes a reproducible evolutionary optimization framework and demonstrates population-level fitness improvement across multiple generations.
