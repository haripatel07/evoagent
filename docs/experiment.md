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


### Phase 7B — Code / AI-Agent Capability Benchmark

Phase 7A established measurable fitness variation on general research tasks. Phase 7B extends that layer with a **controlled Code/AI-Agent capability benchmark** in a separate, additive file: `benchmarks/code_ai_tasks.yaml` (**10 tasks, 8 categories**). It exists so that different agent configurations — planning strategy, reasoning strategy, verification strategy, and response style/temperature — can plausibly produce different outcomes, giving Phase 8 evolutionary experiments a code-oriented fitness landscape to explore. It is deliberately strategy-neutral: no task rewards any particular configuration; the tasks only provide genuine variation.

The tasks are small, deterministic, self-contained, offline, cheap for an LLM, and readable by a small model:

| Category | Count | What it measures | Scoring |
|---|---|---|---|
| code_tracing | 2 | Predict output of a small loop / recursion | `accepted`: exact final value |
| bug_identification | 1 | Identify the defect and its consequence | `contains`: failing-property + wrong-value partial credit |
| bug_fix_reasoning | 1 | Describe the necessary correction | `contains`: what is skipped / range start / 'range' mention |
| algorithm_selection | 1 | Choose the right data structure for a use case | `accepted` |
| complexity_analysis | 2 | Determine time / space complexity | `accepted`: big-O with spelling variants |
| test_case_generation | 1 | Produce specified (input, expected) cases as JSON | `json_keys`: partial credit per matched case |
| constraint_aware_design | 1 | Describe a design satisfying explicit constraints | `contains`: required structural elements |
| code_verification | 1 | Judge whether a solution satisfies requirements | `contains`: TRUE/FALSE verdict token |

**Purpose and scope.** The benchmark measures *code reasoning capabilities*, not the ability to edit a real repository. It deliberately does **not** require external libraries, the internet, filesystem access, shell execution, a repository checkout, compilation, or arbitrary code execution. Evaluating generated code by executing it was rejected because (a) executing model-generated code is unsafe without a sandbox, (b) a sandbox is out of scope for this phase, and (c) the research goal is cheap, deterministic, offline fitness variation. Instead, tasks are authored so their *explicitly specified properties* are evaluated. For description/design tasks, the scoring contract checks the explicitly requested structural elements; for test-generation tasks, exact `[input, expected]` JSON pairs; for verdict tasks, a required TRUE/FALSE token.

**Deterministic evaluation.** Everything reuses the existing `TaskScoring` framework — `accepted`, `contains`, and `json_keys` modes only. There is no semantic similarity, no LLM-as-a-judge, and no network. Where a task has multiple independently verifiable criteria, deterministic partial credit is used (e.g., 0.5 for naming only the failing property, 2/3 for two of three test cases).

**Genome relevance.** These tasks can expose differences between direct vs. plan-first approaches (multi-step tracing, bug-fix reasoning), concise vs. structured reasoning (descriptions with multiple required parts), verification/self-check strategies (bug and verdict tasks), and temperature sensitivity (consistency of exact outputs). The benchmark does **not** make any particular strategy artificially correct.

**Distinction from repository-level benchmarks.** Unlike SWE-bench-style benchmarks (which require checking out a repo, understanding real codebases, writing patches, and executing tests), Phase 7B tasks are self-contained and verifiable without any code execution. This is a capability probe, not a software-engineering benchmark.

**Limitations.** (1) `contains` scoring rewards the presence of required tokens; a correct but differently-worded answer can earn partial credit and an answer that mentions tokens without full reasoning can earn credit it may not deserve. (2) For design tasks only explicitly requested structural properties are checked — design quality beyond those properties is not measured. (3) Negative constraints (e.g., "do not use X") cannot be verified by substring presence and are therefore not scored. (4) No arbitrary model-generated code is executed, so genuinely executable behaviors are not checked. (5) As with Phase 7A, this benchmark provides *measurable fitness variation* for Phase 8; it does **not**, by itself, demonstrate evolutionary improvement, and no such claim is made.

**Regression.** Review 1 (`benchmarks/review1_tasks.yaml`), `results/review1_result.json`, the smoke benchmark remain unchanged. `results/real_llm_result.json` was generated by the Phase 6C real-LLM validation run and is not frozen relative to HEAD. The MockExecutor's Review 1 behavior is untouched; its results are never presented as real LLM performance. The Phase 7B benchmark is additive and shares no task ids with the other benchmark files.


### Phase 8A — Experimental Research Protocol

Phase 8A establishes the **infrastructure and protocol** for rigorous, repeated research experiments that compare three configurations on the Phase 7A/7B benchmarks:

1. **Manual baseline** — a fixed, human-authored genome (`BaselineConfig`, strategy-neutral: `direct` planning, `concise` reasoning, no verification, temperature 0.0). It is a documented comparison reference only; no superiority over the initial or evolved population is claimed or implied.
2. **Initial population** — generation 0 of an evolutionary run (explicit seed, configurable population size).
3. **Evolved population** — the final generation of the same run.

The protocol lives in `src/evoagent/experiments/research.py` (`ResearchExperimentConfig`, `BaselineConfig`, `run_research_experiment()`, `build_research_llm_guardrails()`) with pure metric functions in `src/evoagent/experiments/research_metrics.py`. Default research configuration: `benchmarks/research_tasks.yaml`, seed 42, population 10, generations 5, one run.

**Honesty rules.** The research runner uses a real LLM executor only, under Phase 6A guardrails (call budget, retries, caching) and an explicit seed. A `MockExecutor` supplied to research orchestration is rejected explicitly — the runner never silently falls back to the mock. The runner requires `EVOAGENT_LLM_MODEL` (like Phase 6C) when no executor is injected, probes the provider before spending the study, and fails the run if the budget is exhausted or provider failures occur. No statistical-significance tests are used; no performance claim is made here.

**Benchmark identification.** Every report records `benchmark_path` and a `benchmark_id` formed from the file name plus a short SHA-256 digest of the file bytes, so a modified benchmark file is detected as a distinct benchmark.

**Recording.** Per-individual, per-task evaluation results are recorded via opt-in evaluation recording: `GenerationResult.evaluations` (`IndividualEvaluation` with `task_results: list[EvaluationResult]`) is populated only when `EvolutionEngine(record_evaluations=True)` / `ExperimentConfig(record_evaluations=True)` is set. The default experiment leaves it unset, so the deterministic Review 1 output stays byte-for-byte identical.

**Per-category analysis.** `aggregate_per_category(tasks, individuals)` returns, for each category, the task count and mean score across every (individual, task) result in that category. The report compares these across baseline, initial population (generation 0), and evolved population (final generation).

**Improvement metrics.** `compute_improvement_metrics(initial, final)` returns absolute and relative improvement for each pair (baseline→initial, baseline→evolved, initial→evolved). Relative improvement is `None` when the initial score is 0 (undefined division), reported as "not applicable" rather than an invented percentage.

**Repeated runs / seeds.** `ResearchExperimentConfig.runs` repeats the study; each repetition uses the explicit seed `seed + run_index`. `summarize_runs()` reports count, mean, and sample standard deviation using Python's standard library `statistics` module only — no scipy/numpy/pandas/statistical-test dependency. A single run reports a standard deviation of 0.0.

**Reproducibility.** Metadata persists the experiment id, timestamp, benchmark identification, seed/run seeds, population size, generations, task count, model/executor identity, mutation/tournament/elite settings, guardrail (LLM execution) configuration, baseline configuration, fitness progression per run, and execution statistics. Secrets are never persisted — an API key is reduced to an `api_key_configured` boolean.

**Limitations.**

- A fixed seed controls population creation, selection, and mutation only. LLM provider outputs are non-deterministic, so a fixed seed does **not** make a research run fully deterministic.
- Repeated-run summaries report only mean and standard deviation; they are **not** significance tests and do not imply which configuration is better.
- The baseline is a documented reference genome, not a tuned or superior configuration.
- The protocol is infrastructure: `results/research_result.json` is written only when a real experiment is actually run. No large Phase 8 study has been executed and no improvement is claimed.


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



## Experiment Configuration Reference

The project has four distinct experiment configurations. This table clarifies which numbers belong to which experiment so readers do not confuse them.

| # | Experiment | Population | Runs | Generations | Max Calls | Model | Base URL | Notes |
|---|---|---|---|---|---|---|---|---|
| 1 | **Review 1 deterministic** (default `python -m evoagent`) | 10 | — | 5 | Unlimited (None) | MockExecutor | `http://localhost:11434/v1` (default) | Frozen result: `results/review1_result.json`. 215+ tests pass. |
| 2 | **Phase 6C first real-LLM experiment** (qwen2.5:1.5b, Sep 2026) | 5 | 1 | 2 | 93 | `oc/big-pickle` via `http://127.0.0.1:20128/v1` | Historical artifact; produced with old Big Pickle/OmniRoute config. |
| 3 | **Earlier Phase 8 research artifact** (population-2, single-run) | 2 | 1 | 2 | 93 | `oc/big-pickle` via `http://127.0.0.1:20128/v1` | Retained as historical evidence. Do not present as the final 3-run Phase 8 experiment. |
| 4 | **Intended/reduced Phase 8 research configuration** (NVIDIA validation) | 3 | 3 | 2 | 381 | `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning` via `https://integrate.api.nvidia.com/v1` | NVIDIA API validation. 3 runs with seeds 42, 43, 44. This is the Phase 8 experiment config. |

---

### Phase 8 — Full Research Experiment (Reduced for Review 1)

**Configuration (actual/NVIDIA)**

- Benchmark: `benchmarks/research_tasks.yaml` (18 tasks, 6 categories × 3 difficulty levels)
- Seeds: 42, 43, 44 (3 repeated runs, seed + run_index)
- Population: 3 individuals
- Generations: 2
- Max tokens: 512 (`EVOAGENT_LLM_MAX_TOKENS`)
- Model: `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning` via NVIDIA API
- Base URL: `https://integrate.api.nvidia.com/v1` (`EVOAGENT_LLM_BASE_URL`)
- API key: `NVIDIA_API_KEY` environment variable only (never printed, persisted, or committed)
- Runs: 3 (seeds 42, 43, 44)

**Methodology**
- Fixed manual baseline genome (`BaselineConfig`: direct planning, concise reasoning, no verification, temperature 0.0)
- Initial population = generation 0 of evolutionary run with explicit seed
- Evolved population = final generation (generation 2)
- Per-category analysis via `aggregate_per_category(tasks, individuals)`
- Improvement metrics via `compute_improvement_metrics(initial, final)` (absolute + relative; relative is `None` when initial score is 0)
- Repeated runs report mean and sample standard deviation via `summarize_runs()` (stdlib `statistics` module only)
- Evaluation recording opt-in (`EvolutionEngine(record_evaluations=True)`)
- Phase 6A guardrails enabled: max_calls=381 (auto-computed: runs×pop×tasks×gens + runs×tasks + 1 probe + 2 retry headroom), max_retries=2, use_cache=True, timeout_seconds=60
- Caching enabled (write-through to `results/research_cache.json`; Big Pickle entries are NOT reused as NVIDIA results — keys are model-specific)
- No MockExecutor; real LLM executor only
- Provider probe preflight aborts if unreachable
- Baseline evaluated first; initial population and final generation evaluated across all runs

**Execution constraints**
- Total expected provider calls: 378 nominal (3 runs × 3 population × 18 tasks × 2 generations + 3 × 18 baseline tasks)
- Max calls budget: 381 (378 nominal + 1 probe allowance + 2 retry headroom)
- Estimated runtime: ~45 minutes at ~7s/call (varies by task and provider)
- Caching reduces actual calls where identical genome+task combos recur
- Baseline evaluated first; initial population and final generation evaluated across all runs

**Results (to be populated after experiment completion)**
- Baseline overall mean score
- Initial population overall mean score
- Evolved population overall mean score
- Per-category mean scores across baseline/initial/evolved
- Absolute and relative improvement (baseline→initial, baseline→evolved, initial→evolved)
- Repeated-run statistics: mean and stdev of best/average fitness per run
- Fitness progression per run (best/average per generation)
- Mean and standard deviation across runs

**Per-category analysis (to be populated)**
- instruction_following (3 tasks)
- reasoning (3 tasks)
- structured_output (3 tasks)
- verification (3 tasks)
- planning (3 tasks)
- code_reasoning (3 tasks)

**Limitations**
- A fixed seed controls population creation, selection, and mutation only; LLM provider outputs are non-deterministic, so a fixed seed does NOT make a research run fully deterministic.
- Repeated-run summaries report only mean and standard deviation; they are not significance tests and do not imply which configuration is better.
- The baseline is a documented reference genome, not a tuned or superior configuration.
- Three runs with one model provide limited coverage of the configuration space; results may not generalize.
- No significance tests are performed; the experiment measures observed changes, not proven improvement.
- NVIDIA API key must come from `NVIDIA_API_KEY` environment variable.

**Reproducibility**
- Metadata persists experiment id, timestamp, benchmark identification (path + SHA-256 digest), seed/run seeds, population size, generations, task count, model/executor identity, guardrail configuration, baseline configuration, per-run fitness progression, and execution statistics.
- No API keys or secrets are persisted; an API key is reduced to an `api_key_configured` boolean.
- The experiment is reproducible in the sense that the same config + seeds will re-produce the population/mutation sequence; provider outputs remain non-deterministic.
- Cache file (`results/research_cache.json`) is persisted and can be reused across re-runs with the same config.

**Smoke result preservation**
- Phase 8A smoke validation result preserved at `results/research_smoke_result.json` (population 2, generations 2, runs 1, seed 42).
- The smoke result remains byte-for-byte unchanged. Frozen artifacts: `benchmarks/review1_tasks.yaml`, `benchmarks/smoke_llm_tasks.yaml`, `results/review1_result.json` are unchanged. `results/real_llm_result.json` was generated by the Phase 6C real-LLM validation run and is not frozen relative to HEAD.

**Distinction from prior phases**
- **Phase 8A — Experimental Research Protocol**: infrastructure and protocol description (existing section in this doc).
- **Phase 8 full experiment (Review 1)**: the current NVIDIA reduced experiment (population 3, generations 2, runs 3) generating genuine research data for Review 1 using `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning` via `https://integrate.api.nvidia.com/v1`.

**Phase 8 call-budget distinction**
- **93** = earlier population-2, single-run Phase 8 artifact (and Phase 6C with qwen2.5:1.5b). Do not interpret 93 as the final Phase 8 configuration.
- **381** = intended reduced Phase 8 configuration: 3 runs × 3 population × 18 tasks × 2 generations + 3 × 18 baseline evaluations + 1 probe allowance + 2 retry headroom.

## Phase 8 — Experimental Research (RQ1–RQ6) — Completed 2026-09-21
- RQ1/RQ6: baseline vs evolved comparison infrastructure validated; real execution requires confirmed localhost:11434.
- RQ2–RQ5: parameter sweep, mutation rate, elitism, population size infrastructure prepared; marked incomplete due to MockExecutor limitation.
- All artifacts new-named; protected artifacts untouched.
- Statistical analysis limited to descriptive; no fabricated significance.
- Phase 9 not started.
Phase 9 stage 2: mutation strategy configurable (default INDEPENDENT); diversity metric integrated.
Phase 10 audit (2026-09-21): repository-level capability missing; proposed staged plan (5 stages); safety controls defined; deferred multi-objective/selection/LLM generation; approval required before Stage 1.
Added: diagnosis.py (status: success/incomplete/unsupported/error), patch.py (add/modify/delete, path validation).
Added: evaluation.py, patch_evaluator.py, workflow.py. Tests pass individually.
Phase 11 audit complete (date); stages proposed; approval required before Stage 1.
Files: src/evoagent/dashboard/result_loader.py, registry.py; tests/dashboard/test_stage1.py.
