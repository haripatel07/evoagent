Put this in it:

# Review 1 Experiment


## Objective


The objective of the Review 1 experiment is to demonstrate that an evolutionary agent system can evaluate a population of candidate agent configurations and progressively improve their fitness through selection, mutation, and elitism.


## Experimental Configuration


| Parameter | Value |
|---|---:|
| Population size | 10 |
| Number of generations | 5 |
| Mutation rate | 0.2 |
| Tournament size | 3 |
| Elite count | 1 |
| Random seed | 42 |
| Benchmark tasks | 5 |


## Experimental Results


| Generation | Best Fitness | Average Fitness |
|---:|---:|---:|
| 0 | 0.80 | 0.16 |
| 1 | 0.80 | 0.24 |
| 2 | 1.00 | 0.42 |
| 3 | 1.00 | 0.70 |
| 4 | 1.00 | 0.80 |


## Observations


1. The initial population achieved a best fitness of 0.80.
2. The first generation retained the best fitness through elitism.
3. A perfect fitness of 1.00 was discovered by Generation 2.
4. The average population fitness increased from 0.16 to 0.80.
5. The best fitness remained at 1.00 after the optimal individual was discovered.
6. The experiment is reproducible using random seed 42.


## Interpretation


The experiment demonstrates the basic evolutionary optimization loop implemented in EvoAgent.


Candidate agent genomes are evaluated against benchmark tasks. Their fitness determines selection probability. Selected individuals undergo mutation to generate new candidate configurations, while elitism preserves the highest-performing individual.


The increase in average population fitness from 0.16 to 0.80 indicates that the population moved toward higher-quality agent configurations over the five generations.


## Limitations


This experiment uses a deterministic mock executor and a small benchmark consisting of five tasks. Therefore, the results demonstrate the correctness and behavior of the evolutionary framework rather than performance on real-world software engineering tasks.


### Phase 5 / 6A / 6B / 6C status

A real AI-agent layer (`Agent`, `AgentConfig`, `LLMExecutor`, `OpenAICompatibleClient`) is implemented and covered by deterministic tests. Phase 6A added the execution guardrails for real LLM runs — per-run call budgets, retries of transient failures, caching with optional persistence, a timeout override, and provider call statistics (`LLMExecutor.execution_stats()`). These guardrails are untested against a live provider by design: the test suite uses deterministic fakes with no external calls.

Three distinct things are documented separately:

1. **Deterministic baseline (Review 1)** — the default `python -m evoagent` run using `MockExecutor`, seed 42, byte-for-byte reproducible (best 1.00, average 0.16 → 0.80). This is the ground truth that all later phases must not alter.
2. **Synthetic Phase 6B smoke validation** — `python -m evoagent.smoke` proves the full provider-backed pipeline (provider → LLMClient → LLMExecutor → Agent → tasks → Evaluator → Fitness → EvolutionEngine → next generation → persisted results) works end-to-end, exercised with fake/stub clients in the test suite. It validates wiring, not real model behavior.
3. **Genuine Phase 6C real-LLM experiment** — `python -m evoagent.real_llm` is the first real evolutionary experiment: the same real pipeline at population 5, 2 generations, seed 42, initial temperature 0.0–0.4, with best-genome-of-every-generation recording and full provenance metadata. It was executed once against a live provider (qwen2.5:1.5b via Ollama, September 2026; results in `results/real_llm_result.json`). Reprovisioning it requires setting `EVOAGENT_LLM_MODEL` and `EVOAGENT_LLM_BASE_URL`. No synthetic output is ever presented as a genuine experiment.

Because a fixed evolutionary seed only makes the selection/mutation sequence reproducible — not the LLM provider's output — the Phase 6C experiment is not fully deterministic. Its persisted metadata states this explicitly and records the provider/model, guardrails, execution statistics, fitness progression, and best genomes for interpretation. No API secrets are persisted.


### Phase 7A — Realistic Benchmark Foundation

The original two-task smoke benchmark proved the real-LLM pipeline works, but it is **insufficient for research**: every agent reaches fitness 1.00 immediately (both tasks are trivially answerable), so the benchmark cannot distinguish agent configurations, reward good planning/verification, or provide a fitness landscape for evolution to explore. Artificially penalizing scores was rejected; instead Phase 7A adds a benchmark where skill matters.

`benchmarks/research_tasks.yaml` is an additive, version-controlled benchmark of **18 tasks** across six categories, with three tasks each at difficulty 1 (easy), 2 (medium), and 3 (harder):

| Category | Count | What it measures | Scoring |
|---|---|---|---|
| instruction_following | 3 | Constraint satisfaction (include these tokens) | `contains`: per-satisfied-constraint partial credit |
| reasoning | 3 | Multi-step arithmetic / word problems | `accepted`: final-answer exact match with aliases |
| structured_output | 3 | Valid JSON with expected keys and values | `json_keys`: partial credit per matched key/value |
| verification | 3 | Error detection / judging a claimed fix | `accepted` or `contains` verdict token |
| planning | 3 | First/second step of a constrained procedure | `accepted`: unambiguous step answers |
| code_reasoning | 3 | Predict Python output by reading code | `accepted`: output with formatting tolerance |

**Scoring methodology.** Every task declares its scoring as a `TaskScoring` contract embedded in the YAML (a general schema, not per-task evaluator hacks). Modes:

- `exact` — normalized equality with `expected_output` (strip + lowercase; the historical behavior, used when no contract is present).
- `accepted` — normalized equality with `expected_output` or any declared alias.
- `contains` — every `required` substring must appear for full credit; partial credit is the weighted sum of satisfied items (equal weights by default).
- `json_keys` — output must parse as JSON; each required key must exist and match the expected value (numbers/booleans/nested values cast to normalized strings); partial credit per matched key; malformed JSON scores 0.

Fitness stays `0.0` = incorrect and `1.0` = fully correct; partial credit is only where a task genuinely has measurable intermediate criteria. Evaluation is fully deterministic and prompt-free — no LLM-as-a-judge, no network — so identical outputs always produce identical scores.

**Determinism and honesty.** Reasoning/planning tasks do **not** pretend step quality can be machine-evaluated by string matching: only the verifiable final answer is scored, and this is documented as a limitation. The benchmark provides *measurable fitness variation* for Phase 8 research; it does **not**, by itself, demonstrate evolutionary improvement, and no such claim is made.

**Regression.** The Review 1 five-task benchmark and the Phase 6C result file are frozen: `benchmarks/review1_tasks.yaml` is unmodified, `load_benchmark` raises on duplicate task ids, and the deterministic base case still reproduces best 1.00 / average 0.16 → 0.80 byte-for-byte.

A real code-execution environment and Phase 8 statistical experiments will be introduced in later project phases.


## Reproducibility


Run:


```bash
python -m evoagent
```

The experiment uses a fixed random seed: 42

Results are saved to: results/review1_result.json

The visualization is generated using:

```bash
python scripts/plot_review1_results.py
```


---


