# EvoAgent Experiment Documentation

This is the authoritative methodology document: research questions, experiment design, the E0–E16 matrix, validity rules, and final statuses. Raw evidence lives under `results/final/`; the RQ-by-RQ synthesis and integrity audit live under `results/final/final_research/`; authorization records live in `docs/authorization.md`.

> Provenance note: the first line of this file historically contained leftover template text ("Put this in it:"); it was removed on 2026-09-21 during the Phase 12 documentation baseline. No historical content was deleted. The file was updated 2026-09-22 (Phase C) and reconciled against the final research artifacts on 2026-09-30.

---

## Research Questions

| ID | Question | Status | Answered by |
|---|---|---|---|
| **RQ-1** | Can evolutionary optimization discover better agent configurations than manual design? | **Answered: not demonstrated** (descriptive) | E1 (3 seeds), E2, E4, E5–E11 |
| **RQ-S4 / EXP-D** | Does preserving population diversity improve evolutionary search? | **UNANSWERED** — trigger never fired in 3 replications | E8, E8_FOLLOWUP, E8_FOLLOWUP2 |
| **RQ-S7 / EXP-F** | Is fitness stable under provider nondeterminism for the E1 best evolved genome? | **Answered descriptively** — R = 0.9358 at k=3 | E13 |
| **Efficiency / telemetry** | What are the latency, token, cache, and call-cost characteristics of the runs? | **Answered descriptively** (0 new calls) | E12 |
| **Gene importance** | Which genome genes matter? | **Answered descriptively only** — single seed, no significance | E14 |
| **Longer-horizon behavior** | What happens over 10 generations? | **Answered descriptively only** — single seed | E15 |
| **Cross-model generalization** | Does the conclusion hold on a second model? | **UNANSWERED — E16 PARTIALLY EXECUTED** (§24 authorized and spent 2026-10-06; arm `qwen1_5b` COMPLETED 48/99 calls, arm `llama3_2` INCOMPLETE 54/99 calls, no `result.json`; §25 recovery PREPARED / NOT AUTHORIZED / NOT EXECUTED) | E16 |

The RQ texts are quoted verbatim in `results/final/final_research/RQ_EVIDENCE_SYNTHESIS.md`; experiment IDs map to authorization sheets in `docs/authorization.md`.

---

## Final Status Summary

**Completed with evidence (27 `result.json` artifacts under `results/final/`):** E0, E1, E2, E3 (inside E1), E4, E5–E11, E8 + 2 replications, E12, E13, E14, E15.

**Unanswered:** RQ-S4 / EXP-D — the diversity-preservation mechanism was implemented, tested, and executed three times, but the `diversity < 0.5` trigger was never satisfied.

**Partially executed:** E16 (cross-model) — **E16 PARTIALLY EXECUTED** (`docs/authorization.md` §24, authorized in-session and spent 2026-10-06): arm `qwen1_5b` **COMPLETED** with 48/99 provider calls (best 0.8333, mean 0.7604); arm `llama3_2` is **INCOMPLETE** after 54/99 provider calls (51 ok, 3 non-retryable `TimeoutError`, 4/4 generations) and never wrote `result.json`. The gate ships closed again. The **§25 recovery sheet is PREPARED / NOT AUTHORIZED / NOT EXECUTED** (0 provider calls), so cross-model claims stay unavailable under validity rule 7.

**Total provider calls:** **1,720 for E0–E15** (measured: sum of `budget_used_calls` across the 27 completed artifacts) **+ 102 for E16** (48 + 54) **= 1,822**. E12 analyzed 1,546 of the E0–E15 figure across 23 artifacts that existed when it ran.

**Selected measured results** (all descriptive; single seed unless noted):

| Experiment | Result |
|---|---|
| E1 (primary, seeds 42/43/44, via recovery) | baseline 0.6111 > initial 0.5556 > evolved 0.5069 |
| E2 (static baseline) | 0.6111 |
| E4 (random search, K=12) | best 0.6111, mean 0.5239 |
| E5–E11 (ablation arms) | best fitness 0.8333 (E5-b reached 1.0000); final means 0.7917–0.8333 |
| E8 ×3 (diversity preservation) | never triggered; 0 immigrants in every arm |
| E13 (robustness, k=3) | R = 0.9358, mean 0.5370, SD 0.0321, 17/18 tasks consistent |
| E14 (ablation, 5 arms) | all best 0.8333; final means control 0.8333 … verification-frozen 0.5833 |
| E15 (10 generations) | best 0.8333 flat from gen 0; final mean 0.6667; diversity 1.0 → 0.75 |

No statistical significance tests were performed and no improvement over baseline is claimed.

---

## Review 1 Experiment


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
3. **Phase 6C real-LLM experiment (artifact cache-only)** — `python -m evoagent.real_llm` is the first real evolutionary experiment path: the same real pipeline at population 5, 2 generations, seed 42, with best-genome-of-every-generation recording and full provenance metadata. The recorded artifact `results/real_llm_result.json` shows **cache-only** execution (`successful_calls: 0`, `cache_hits: 21`, `budget_used_calls: 0`); it does **not** evidence a live provider run. A genuine Phase 6C live run remains **UNPERFORMED**. (A separate authorized Phase 12 pilot did complete on the same local Ollama provider — see §Phase 12 below.) No synthetic output is ever presented as a genuine experiment, and cache-only output is never presented as a live run.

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

**Regression.** Review 1 (`benchmarks/review1_tasks.yaml`), `results/review1_result.json`, the smoke benchmark remain unchanged. `results/real_llm_result.json` records a cache-only Phase 6C run (`successful_calls: 0`, `cache_hits: 21`) and is not frozen relative to HEAD. The MockExecutor's Review 1 behavior is untouched; its results are never presented as real LLM performance, and the cache-only Phase 6C artifact is never presented as evidence of a live run. The Phase 7B benchmark is additive and shares no task ids with the other benchmark files.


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
- The protocol is infrastructure: `results/research_result.json` (historical, `oc/big-pickle`) is the only completed live research-shaped artifact; the intended multi-run study was never executed under the original NVIDIA plan. Future studies follow the E0–E16 matrix above under per-batch authorization. No improvement is claimed.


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

The project has several distinct experiment configurations. This table clarifies which numbers belong to which experiment so readers do not confuse them. All rows below are reconciled against the on-disk result artifacts (2026-09-21).

| # | Experiment | Pop | Runs | Gens | Max Calls | Model | Base URL | Evidence / status |
|---|---|---|---|---|---|---|---|---|
| 1 | **Review 1 deterministic** (default `python -m evoagent`) | 10 | — | 5 | Unlimited (None) | MockExecutor | none | Frozen result: `results/review1_result.json` (best 1.00, avg 0.16→0.80). |
| 2 | **Phase 6B/6C artifacts (cache-only)** — smoke + first real-LLM experiment artifacts | 3 / 5 | 1 / 1 | 2 / 2 | 15 / 23 | `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning` (smoke) / `qwen2.5:1.5b` (6C) | `https://integrate.api.nvidia.com/v1` / `http://localhost:11434/v1` | `results/smoke_llm_result.json` (`successful_calls: 0`, `cache_hits: 13`) and `results/real_llm_result.json` (`successful_calls: 0`, `cache_hits: 21`). **Cache-only — no live run evidenced.** |
| 3 | **Genuinely-executed research artifact** | 2 | 1 | 2 | 93 | `oc/big-pickle` | `http://127.0.0.1:20128/v1` | `results/research_result.json`: `successful_calls: 54`, `budget_used_calls: 54`. Single run, seed 42. Retained as historical evidence only; not the intended Phase 8 study. `results/research_smoke_result.json` is byte-identical to it. |
| 4 | **Intended reduced Phase 8 configuration (NVIDIA)** — safety | 3 | 3 | 2 | 381 | `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning` | `https://integrate.api.nvidia.com/v1` | **NOT EXECUTED.** Planned 3-run study (seeds 42, 43, 44). NVIDIA validation recorded 376 transient failures (infrastructure-only); no completed Phase 8 study exists. Cloud/paid APIs are now forbidden. |
| 5 | **Phase 12 OpenCode pilot (authorized)** | 2 | 1 | 1 | 5 | `qwen2.5:1.5b` | `http://localhost:11434/v1` | **COMPLETED 2026-09-22** — `results/phase12_opencode_pilot/result.json`: 3 successful / 0 failed, budget 3/5, cache 0/0, fitness 0.0, `authorization.granted=true`. Single-task plumbing proof, not a research result. |
| 6 | **Experiment matrix E0–E16** | varies | varies | varies | per-row | local Ollama (`qwen2.5:1.5b`; alternative candidate 2 `llama3.2` pulled 2026-10-06, `qwen2.5:3b` never installed) | `http://localhost:11434/v1` | **COMPLETED for E0–E15** (see §Experiment Matrix and §Final Status Summary); **E16 PARTIALLY EXECUTED** (`docs/authorization.md` §24: batch authorized in-session and spent 2026-10-06 — arm `qwen1_5b` COMPLETED 48/99 calls, arm `llama3_2` INCOMPLETE 54/99 calls with no `result.json`; §25 recovery PREPARED / NOT AUTHORIZED / NOT EXECUTED, 0 calls). |

> Earlier drafts of this table wrongly attributed 93 calls to "Phase 6C qwen2.5:1.5b" and described the Phase 6C artifact as a live execution; both are corrected above to match the artifacts.

---

### Phase 8 — Full Research Experiment (Reduced for Review 1)

> **Status: NOT EXECUTED.** This section documents the *intended* reduced configuration. NVIDIA validation recorded 376 transient provider failures and produced no completed study; the final 3-run Phase 8 study was never run. No Phase 8 improvement claim exists. Cloud/paid APIs are now forbidden; any future study uses a local provider under `docs/authorization.md`.

**Configuration (intended/reduced, not executed)**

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

**Results (UNPERFORMED — to be populated only after a future authorized experiment completion)**
- Baseline overall mean score
- Initial population overall mean score
- Evolved population overall mean score
- Per-category mean scores across baseline/initial/evolved
- Absolute and relative improvement (baseline→initial, baseline→evolved, initial→evolved)
- Repeated-run statistics: mean and stdev of best/average fitness per run
- Fitness progression per run (best/average per generation)
- Mean and standard deviation across runs

**Per-category analysis (UNPERFORMED — to be populated)**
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
- The smoke result is byte-for-byte identical to `results/research_result.json` (audited 2026-09-21). Frozen artifacts: `benchmarks/review1_tasks.yaml`, `benchmarks/smoke_llm_tasks.yaml`, `results/review1_result.json` are unchanged. `results/real_llm_result.json` records a cache-only Phase 6C run and is not frozen relative to HEAD.

**Distinction from prior phases**
- **Phase 8A — Experimental Research Protocol**: infrastructure and protocol description (existing section in this doc).
- **Phase 8 full experiment (Review 1)**: the NVIDIA reduced experiment (population 3, generations 2, runs 3) was **never executed**; no completed study exists. The intended successor is the experiment matrix E0–E16 (local Ollama, per-batch authorization), not a cloud rerun.

**Phase 8 call-budget distinction**
- **93** = the genuinely-executed population-2, single-run Phase 8 artifact (`results/research_result.json`). The Phase 6C artifact uses a different budget (23); do not interpret 93 as the final Phase 8 configuration.
- **381** = intended reduced Phase 8 configuration: 3 runs × 3 population × 18 tasks × 2 generations + 3 × 18 baseline evaluations + 1 probe allowance + 2 retry headroom.

## Phase 8 — Experimental Research (RQ1–RQ6)

The Phase 8 infrastructure stage completed 2026-09-21; at that time no study had been executed (the placeholder artifacts `results/phase8_rq*.json` are labelled `MOCK_ONLY_INFRASTRUCTURE_VALIDATION` and are not research results). The studies themselves were subsequently executed under the E0–E16 matrix:

- **RQ1 (baseline vs initial vs evolved): evidence produced by E1** (2026-09-27, `COMPLETED_VIA_RECOVERY`) — `results/final/e1_research_fresh/result.json`, baseline 0.6111 / initial 0.5556 / evolved 0.5069 over 3 seeds; comparison arms **E2 (static) and E4 (random search) COMPLETED** 2026-09-27. Formal conclusion recorded in `results/final/final_research/RQ_EVIDENCE_SYNTHESIS.md`: **no improvement demonstrated.**
- **RQ2–RQ5 (parameter sweep, mutation rate, elitism, population size): EXECUTED / COMPLETED** as E9, E10, E11 (batch B3A, 2026-09-28), with reuse arms finalized read-only via §16. Descriptive single-seed results only.
- **RQ6 replication: INCOMPLETE** — no multi-seed replication beyond E1's three recovered seeds; no significance testing.
- Artifacts new-named; protected artifacts untouched; statistical analysis limited to descriptive.

Supplementary engineering history recorded in this file (unchanged):

- Phase 9 stage 2: mutation strategy configurable (default INDEPENDENT); diversity metric integrated.
- Phase 10 audit (2026-09-21): repository-level capability missing; staged plan proposed; safety controls defined; deferred multi-objective/selection/LLM generation. Added `diagnosis.py` (status: success/incomplete/unsupported/error), `patch.py` (add/modify/delete, path validation), `evaluation.py`, `patch_evaluator.py`, `workflow.py`.
- Phase 11 audit complete (2026-09-21); stages proposed. Added `src/evoagent/dashboard/result_loader.py`, `registry.py`, `tests/dashboard/test_stage1.py` (the stage tests were replaced on 2026-10-01 by `tests/dashboard/test_api_server.py`, `test_registry.py`, `test_content.py` when the old static dashboard was removed; see `docs/PACKAGE_MANIFEST.md` §8).

## Phase 12 — Finalization, Audit, and Authorized Pilot (2026-09-21 design; 2026-09-22 execution)

Phase 12 stages and honest status:

- **Stage 1 (audit, VERIFIED):** repository documentation implementation/evidence audit completed; contradicted artifact claims identified (Phase 6B/6C result files are cache-only; test-count drift; README stale status).
- **Stage 2 (first attempt, BLOCKED):** a small real-LLM pilot was designed and its pre-flight verified (Ollama `localhost:11434` reachable; `qwen2.5:1.5b` present). Execution was stopped **before any call**; `results/phase12_stage2_pilot/` records the honest stopped state with the preserved reason `security_classifier_denied_execution_authorization_not_established`.
- **Stage 3 (halted-pilot analysis, VERIFIED):** stopped-pilot state analyzed with zero fabricated metrics.
- **Stage 4A (auth-gate diagnosis, VERIFIED):** no in-repo security classifier, no documented authorization workflow, no authorization field in the Stage 2 config. The only `Authorization` header is provider API-key authentication in `src/evoagent/llm/client.py`.
- **Stage 4B (design, VERIFIED):** authorization workflow specified in `docs/authorization.md`; canonical current-state context added at `context.md`; README and this document corrected to match artifacts. A dedicated pilot entry point (`src/evoagent/experiments/pilot.py`) implements the exact authorized configuration for the smallest run.
- **Stage 5 (repair + authorized execution, COMPLETED 2026-09-22):** pilot entry-point defect repaired (5 edits; see WORKLOG 2026-09-22); attempt 3 executed under explicit per-session user authorization per `docs/authorization.md`. Result: `status=COMPLETED`, local Ollama `http://localhost:11434/v1`, model `qwen2.5:1.5b`, task `coding_001`, population 2, generations 1, seed 42, budget 5, timeout 30 s, retries 1, cache disabled, output `results/phase12_opencode_pilot/`; **3 successful / 0 failed calls, budget 3/5 used, cache 0/0, retries 0, best fitness 0.0 honestly recorded, `authorization.granted=true`**. Single-task, one-generation plumbing proof — **not** an evolutionary-improvement result. Artifact: `results/phase12_opencode_pilot/result.json` (md5 `1f38298cf8df6cff30e05f882606937f`).

**Further real-LLM executions** (larger budgets, multi-generation studies, sweeps) each require a **new** explicit per-session authorization with a fresh sheet in `docs/authorization.md`. The planned research program is the experiment matrix below.

---

## Experiment Matrix E0–E16

> **Status (2026-09-27):** **E0 COMPLETED** under explicit per-session authorization (local Ollama only; artifact `results/final/e0_calibration/result.json`). **E1 previous attempt PARTIALLY EXECUTED (2026-09-22) / ABANDONED AS PRIMARY RESEARCH EVIDENCE** — 295 cached responses preserved under `results/final/e1_research/` + archive `results/final/e1_partial_2026-09-22/`; baseline never ran; no `result.json`; not a completed study. **Fresh E1 AUTHORIZED_RUN_FAILED (2026-09-23) → RECOVERY EXECUTED (2026-09-27): `COMPLETED_VIA_RECOVERY`**, artifact `results/final/e1_research_fresh/result.json` (414 successful / 1 preserved historical failure; budget **417/669**; 18 new calls = baseline only; seed caches byte-identical). **E2 + E4 COMPLETED** (2026-09-27, authorization batch **B2**, E4 finished via the §12 resume after its first attempt failed; E2 19/21 calls, E4 217/219 calls, combined **236/240**); E5–E11 SPLIT (2026-09-28) after the B3 execution-safety correction and then **AUTHORIZED + EXECUTED under batch B3A** (`docs/authorization.md` §14, exact in-session confirmation, ceiling **685**): **8/9 Group A arms COMPLETED** (`e5_arm_a` 24/75, `e5_arm_b` 42/75, `e6_llm_guided` 51/85, `e7_arm_b` 42/75, `e9_rate_0_4` 54/75, `e10_elite_0` 42/75, `e10_elite_2` 36/75, `e11_pop_2` 24/39), **`e11_pop_6` INCOMPLETE → RECOVERED (2026-09-28, §15)** (attempt 1: 1 non-retryable 60 s timeout failed validation after all 3 generations ran, `failure.json` preserved; authorized recovery executed the single missing evaluation: **`COMPLETED_VIA_RECOVERY`**, 1 new call, final **73/111**, ceiling never reset), batch spent **387/685** (+1 recovery call = 388 counted against the original B3A arm ceilings, still ≤ 685); the 6 reuse arms are **Group B — controls COMPLETED and REUSABLE, reuse readiness verified read-only 2026-09-28** (§16.1: exact fingerprint + COMPLETED + 0 failed + not exhausted + 0 new calls; finalization **EXECUTED via `docs/authorization.md` §16 (2026-09-28, read-only, 0 new calls, 5/5 arms FINALIZED by in-place reference)**; never inside the 685); **E8 EXECUTED (§17, 2026-09-28) — NON-TRIGGERING** (diversity 0.75 > threshold 0.5, 0 immigrants); **E8 FOLLOW-UP EXECUTED (§18, seed 43, 2026-09-28) / COMPLETED** — artifact `results/final/e8_preservation_followup/{control_off,treatment_on}/result.json`, trigger never fired again; **E8 FOLLOW-UP 2 EXECUTED (§19, seed 44, 2026-09-30) / COMPLETED** — artifact `results/final/e8_preservation_followup2/{control_off,treatment_on}/result.json`, trigger never fired; note the `docs/authorization.md` §17, §18 and §19 headings were never rewritten and still print PREPARED / NOT AUTHORIZED / NOT EXECUTED (superseded by the artifacts; `results/final/final_research/INTEGRITY_AUDIT.md` records all three batches as executed); original E8 results preserved; old B3 `e8_arm_b` BLOCKED; **E13 EXECUTED (§20, 2026-09-29, target genome clarified below; in-session confirmation, 55/57 calls, 0 failed) / COMPLETED** — `R = 0.9358`, mean 0.5370, SD 0.0321, per-task consistency 0.9444 (descriptive, k=3, artifact `results/final/e13_robustness/result.json`); **E14 EXECUTED (§21, 2026-09-29, in-session confirmation, 240/495 calls, 0 failed) / COMPLETED** — 5/5 arms, artifacts `results/final/e14_ablation/*/result.json` (descriptive only, single seed 42); **E12 EXECUTED (analysis-only, 2026-09-29, 0 new calls) / COMPLETED** — artifact `results/final/e12_efficiency/result.json` (efficiency: latency, tokens, wall-clock over the completed E0–E14 artifacts; no authorization sheet required for analysis-only); **E15 EXECUTED (§22, 2026-09-29, in-session confirmation, 84/243 calls, 0 failed) / COMPLETED** — single run, T6, pop 4, gens 10, seed 42; best 0.8333, final-gen mean 0.6667, mean over generations 0.7417; cache 157 hits / 84 misses (84 used ≪ 186 expected because many offspring hit the cache); artifact `results/final/e15_ten_gen/result.json` (descriptive only, single seed 42, no significance); **E16 PARTIALLY EXECUTED (§24, 2026-10-06)** — batch B6 authorized in-session, confirmation string SPENT; `qwen1_5b` COMPLETED (48/99 calls) and `llama3_2` INCOMPLETE (54/99 calls, 3 non-retryable timeouts, no `result.json`); §25 recovery prepared, not authorized, not executed. Never present unexecuted or partial rows as completed. Batches: B0 (E0, done), B1 (E1–E4), B2 (E5–E8), B3 (E9–E11), B4 (E12 analysis-only), B5 (E13–E15), B6 (E16, **PARTIALLY EXECUTED** per §24, §25 recovery prepared and not authorized, `docs/authorization.md`). *(Authorization label note: the E2+E4 preparation is called "batch B2" per instruction; the B1/B2 column above was not rewritten — see `docs/authorization.md` §11.)* Each remaining execution batch requires fresh per-session authorization. Full validity rules: §Validity Rules below.

> **§-numbering crosswalk (2026-10-06):** `docs/authorization.md` grew new sections while the campaign ran, so its **heading numbers are the current ones** and every reference made during execution keeps the number it was typed with. This document uses the current headings: **E13 = §20, E14 = §21, E15 = §22, E8 (seed 42) = §17, E8 follow-up (seed 43) = §18, E8 follow-up 2 (seed 44) = §19, E16 blocked record (2026-09-30) = §23, E16 current sheet (2026-10-06) = §24**. The drivers, preflights, typed confirmation strings and `result.json` authorization blocks still say E13 §19, E14 §20, E15 §21 — those are evidence and are never rewritten. Sub-headings inside `authorization.md` also keep their original prefixes (E14's budget is printed `### 20.2` inside `## 21.`), so subsection references are quoted as printed. Finally, the §17, §18 and §19 **headings still read "PREPARED / NOT AUTHORIZED / NOT EXECUTED"** although all three batches ran; the artifacts and `results/final/final_research/INTEGRITY_AUDIT.md` supersede those headings.

**Task sets:** **T18** = full `benchmarks/research_tasks.yaml` (18 tasks); **T6** = subset `instr_001`, `reas_001`, `struct_001`, `ver_001`, `plan_001`, `code_001` (one per category). Never mix task sets within a comparison.

**Call formula (cache ON, per run):** provider ≈ `pop×T + (G−1)×(pop−elite)×T + baseline_T + probe(1) [+ llm-guided mutations]`. Guardrail formula (E1, shared baseline): `runs×pop×T×G + T + probe + headroom(2; 3 if llm-guided)` — the manual baseline is evaluated **once after all runs** (shared control, billed once), not once per seed.

**Cache policy:** ON within a run; isolated per phase. **E1 (fresh run):** one cache file **per seed** — `results/final/e1_research_fresh/e1_cache_seed_{42,43,44}.json` — plus one **shared-baseline** file `results/final/e1_research_fresh/e1_cache_baseline.json`, all derived from the study template `results/final/e1_research_fresh/e1_cache.json` by `run_research_experiment`. Physical file separation makes cross-seed reuse impossible (the cache key does not contain the seed, so key equality across seeds is possible in principle and must not be relied on); within-seed hits (elite re-evaluations and the seed-42 probe overlap) are preserved. **Partial-attempt caches** under `results/final/e1_research/` (archive: `results/final/e1_partial_2026-09-22/`) are incident evidence only — never copied into the fresh paths, never merged with a new budget. **Compared arms (E2/E3/E4 vs E1, ablation arms):** one cache file per (experiment, arm), with one file per seed when seeds run in a multi-seed invocation — never shared across compared arms or seeds. Robustness (E13) uses cache OFF (independent samples).

| ID | Batch | Purpose | Tasks | Pop | Gens | Seeds | Est. provider calls | Status |
|---|---|---|---|---|---|---|---|---|
| E0 | B0 | Instrumentation calibration (latency/token/lineage smoke) | T6 | 2 | 1 | 42 | ~13 (measured: 12 successful / 0 failed; budget 12/20; cache 1 hit / 12 miss) | **COMPLETED** (2026-09-22, authorized) — instrumentation calibration only, not a research conclusion |
| E1 | B1 | Research protocol (primary): evolution + manual baseline | T18 | 4 | 3 | 42,43,44 | ~669 total / ~559 provider (incl. E3 baseline billed once) | **COMPLETED_VIA_RECOVERY (2026-09-27)** — `results/final/e1_research_fresh/result.json`; AUTHORIZED_RUN_FAILED 2026-09-23 then authorized recovery: 414 ok / 1 preserved historical failure, budget **417/669**, 18 new calls (baseline only); prior partial attempt remains incident evidence only. Descriptive outcome (no improvement claim): baseline 0.6111 > initial 0.5556 > evolved 0.5069 |
| E2 | B1 | Static baseline (manual genome, no evolution) | T18 | — | — | — | **21** ceiling (19 used) | **COMPLETED (2026-09-27, authorized batch B2)** — `results/final/e2_static/result.json`; fitness **0.6111**, 19 ok / 0 failed, budget 19/21, 6 categories; descriptive only, no RQ-1 claim |
| E3 | B1 | Manual baseline (shared control, billed inside E1) | T18 | — | — | 42 | (included in E1) | **COMPLETED inside E1 (2026-09-27)** — shared baseline evaluated once during E1 recovery; 18 entries in `e1_cache_baseline.json`; mean **0.6111** |
| E4 | B1 | Random-search baseline, K = pop×gens = 12 sampled genomes | T18 | — | — | 42 | **219** ceiling (217 used) | **COMPLETED (2026-09-27, authorized batch B2 + §12 resume)** — `results/final/e4_random_search/result.json`; best **0.6111**, mean **0.5239** (12 genomes); 216 ok / 1 historical failed, budget 217/219; attempt 1 failed on a non-retryable timeout (record kept in `failure.json`) and attempt 2 resumed with prior usage pre-charged; descriptive only, no RQ-1 claim |
| E5 | B2 | Mutation strategy: none vs random (rate 0) | T6 | 4 | 3 | 42 | Group A: 75 + 75 (expected 24 + 60) | **COMPLETED (2026-09-28, B3A Group A, §14)** — `e5_arm_a` 24/75 calls, best 0.8333; `e5_arm_b` 42/75 calls, best 1.0000; 0 failed calls; artifacts `results/final/e5_mutation_arms/{arm_a_rate_0_0,arm_b_rate_0_2}/result.json` |
| E6 | B2 | LLM-guided mutation vs random mutation (E5-B) | T6 | 4 | 3 | 42 | Group A: **85** (75 + 9 guided-mutation calls + 1), expected 69 | **COMPLETED (2026-09-28, B3A Group A, §14)** — `e6_llm_guided` 51/85 calls (42 evaluation + 9 guided-mutation, 2 guided fallbacks to random), best 0.8333, 0 failed calls; mutation cache OFF; artifact `results/final/e6_llm_guided/result.json` |
| E7 | B2 | Crossover on vs off | T6 | 4 | 3 | 42 | arm B (Group A): 75 (expected 60); arm A (Group B, reuse): 0 | arm B **COMPLETED (2026-09-28, B3A Group A, §14)** — `e7_arm_b` 42/75 calls, best 0.8333, 0 failed; `e7_arm_a` **FINALIZED via §16 (2026-09-28, read-only, 0 new calls)** — exact-fingerprint reuse of the COMPLETED `e5_arm_b` control, referenced in place |
| E8 | B2 | Diversity preservation on vs off | T6 | 4 | 3 | 42, 43, 44 | **§17: EXECUTED (seed 42, 2026-09-28) — NON-TRIGGERING** (diversity 0.75, 0 immigrants); **§18 follow-up: EXECUTED (seed 43, 2026-09-28); §19 follow-up: EXECUTED (seed 44, 2026-09-30)** | **§17: COMPLETED — NON-TRIGGERING** (diversity 0.75 > 0.5, no immigrants); **§18 and §19 follow-ups: COMPLETED** — `e8_preservation_followup/` (seed 43) and `e8_preservation_followup2/` (seed 44), both arms each; trigger never fired in any replication; `docs/authorization.md` §17, §18 and §19 status text was never updated and still reads PREPARED / UNPERFORMED (superseded by the artifacts); original E8 results preserved; old `e8_arm_b` **BLOCKED**. **No OFF-vs-OFF substitution, no duplicate control run, no fabricated immigrant events.** RQ-S4 / EXP-D cannot be answered by the other arms (§14.4) — the question remains **UNANSWERED** |
| E9 | B3 | Mutation rate ∈ {0, 0.2, 0.4} | T6 | 4 | 3 | 42 | rate 0.4 (Group A): 75 (expected 60); rates 0.0 / 0.2 (Group B): 0 | rate 0.4 **COMPLETED (2026-09-28, B3A Group A, §14)** — `e9_rate_0_4` 54/75 calls, best 0.8333; rates 0.0 and 0.2 **FINALIZED via §16 (2026-09-28, read-only, 0 new calls)** — rate 0.0 references `e5_arm_a`, rate 0.2 references `e5_arm_b` (exact fingerprint, in place) |
| E10 | B3 | Elitism ∈ {0, 1, 2} | T6 | 4 | 3 | 42 | elite 0 and 2 (Group A): 75 + 75 (expected 72 + 48); elite 1 (Group B): 0 | elite 0 **COMPLETED** (42/75, best 0.8333) and elite 2 **COMPLETED** (36/75, best 0.8333), 2026-09-28 B3A Group A §14, 0 failed; elite 1 **FINALIZED via §16 (2026-09-28, read-only, 0 new calls)** (exact-fingerprint reuse of `e5_arm_b`, referenced in place) |
| E11 | B3 | Population size ∈ {2, 4, 6} | T6 | 2 / 4 / 6 | 3 | 42 | pop 2 and 6 (Group A): 39 + 111 (expected 24 + 96); pop 4 (Group B): 0 | pop 2 **COMPLETED** (24/39, best 0.8333); pop 6 **INCOMPLETE → RECOVERED (2026-09-28)** — attempt 1 hit 1 non-retryable 60 s timeout at validation (`failure.json` preserved); recovered under `docs/authorization.md` §15 with **1 new call** → `result.json` **`COMPLETED_VIA_RECOVERY`**, final budget **73/111** (72 attempt-1 + 1 recovery, ceiling never reset), best 0.8333; pop 4 **FINALIZED via §16 (2026-09-28, read-only, 0 new calls)** (exact-fingerprint reuse of `e5_arm_b`, referenced in place) |
| E12 | B4 | Efficiency analysis (latency, tokens, wall-clock) — analysis-only over E0–E11 artifacts | — | — | — | — | 0 new calls | EXECUTED (analysis-only, 2026-09-29, 0 new calls) / COMPLETED — artifact `results/final/e12_efficiency/result.json` |
| E13 | B5 | Robustness: 3 re-evaluations × T18, `R = max(0, 1 − 2·SD(f_i))`, cache OFF | T18 | — | — | seed-42 primary evolved elite (clarified 2026-09-29; plan originally said "best genomes") | 55 used, **ceiling 57** | **EXECUTED (§20, 2026-09-29) / COMPLETED** — single fixed target: reconstructed seed-42 elite `direct/concise/self_check/0.24`; k=3 × 18 + 1 probe; cache OFF; **R = 0.9358** (raw `[0.5, 0.5556, 0.5556]`, mean 0.5370, SD 0.0321, per-task consistency 0.9444 — only `ver_002` flipped); 55/57 calls, 0 failed, cache 0/0; artifact `results/final/e13_robustness/result.json` |
| E14 | B5 | Ablation: control + 4 frozen-gene arms (planning/reasoning/verification/temperature) | T6 | 4 | 4 | 42 | +4 arms ≈ 248 **(STALE** — fits only gens 3 + a reused control; recomputed from source = 5 fresh arms, **495 max / 390 expected**, §20.2**)** | **EXECUTED (§21, 2026-09-29) / COMPLETED** — 5/5 arms COMPLETED (unfrozen control + one frozen gene each), T6, gens 4, seed 42; frozen values = E1's seed-42 selected configuration `direct/concise/self_check/0.24` (documented before the run); **240/495 calls, 0 failed** (per arm 54/48/54/48/36 of 99); best 0.8333 all arms; final-gen mean: control 0.8333, planning 0.7917, reasoning 0.7500, verification 0.5833, temperature 0.7083 (descriptive, single seed 42, no significance); artifacts `results/final/e14_ablation/*/result.json`; batch B5 |
| E15 | B5 | 10-generation experiment | T6 | 4 | 10 | 42 | ~187 / ~243 guardrail (ESTIMATED) — recomputed from source: **243 max / 186 expected** (ceiling exact; expected +1 = the probe line item vs ~187) | **EXECUTED (§22, 2026-09-29) / COMPLETED** — in-session confirmation, **84/243 calls, 0 failed** (157 hits / 84 misses; below 186 expected because more offspring hit the cache); best 0.8333, final-gen mean 0.6667; descriptive single seed 42; artifact `results/final/e15_ten_gen/result.json` |
| E16 | B6 | Cross-model (qwen2.5:3b preferred, alt llama3.2:3b) vs qwen2.5:1.5b | T6 | 4 | 4 | 42 | ~2 arms | **E16 PARTIALLY EXECUTED (2026-10-06, §24)** — `llama3.2:latest` (2.02 GB, the documented alternative) pulled 2026-10-06 with explicit user approval and addressed only by its full installed tag; infrastructure now exists (`src/evoagent/experiments/e16_crossmodel.py`, `scripts/run_e16.py`, `scripts/preflight_e16.py`, `tests/experiments/test_e16_preparation.py`, `docs/authorization.md` §24 sheet, exact string **SPENT**, gate closed again after the run); budgets recomputed from source: **198 max / 156 expected** for the fresh pair (arm `qwen1_5b` **COMPLETED 48/99**; arm `llama3_2` **INCOMPLETE 54/99**, no `result.json`); `qwen2.5:3b` remains uninstalled and no arbitrary substitution is allowed; **102 provider calls spent (48 + 54), cross-model conclusions still unavailable** (validity rule 7 requires a *completed* E16; §25 recovery prepared, not authorized, not executed) |

> **E16 closure (2026-09-30):** E16 is formally BLOCKED / UNPERFORMED. The required second model (`qwen2.5:3b` preferred, `llama3.2:3b` alternative) is not installed on the local Ollama instance. The project's authorization workflow requires explicit per-session user approval for any `ollama pull`; no model pull was performed and none will be performed during finalization. No E16 infrastructure (experiment module, driver, preflight, tests, authorization sheet) exists. Cross-model claims (RQ requiring E16) are therefore unavailable. E16 is not a failed experiment; it is BLOCKED by the local-only/no-pull constraint documented in Validity Rule 6 and 7. **Update (2026-10-06):** the alternative second model (`llama3.2`, 2.02 GB) was pulled with explicit user approval, so the no-pull blocker is lifted; E16 nevertheless remains **BLOCKED / UNPERFORMED** because no E16 module, driver, preflight, test or authorization sheet exists and no batch has been authorized. Reopening it requires a fresh sheet in `docs/authorization.md` and an in-session confirmation, exactly like every other batch. **Preparation update (2026-10-06):** E16 infrastructure was then built offline and the fresh-pair design decision recorded — module, driver (closed gate), 18-check offline preflight, preparation tests and the `docs/authorization.md` **§24** sheet now exist, so E16 was **PREPARED / NOT AUTHORIZED / NOT EXECUTED** as of that pass. The §23 status above is kept as the dated record of the blocked state. **Execution update (2026-10-06, CURRENT):** §24 was then authorized in-session and its exact confirmation string was **SPENT**; batch B6 ran sequentially — arm `qwen1_5b` **COMPLETED** (48/99 calls, best 0.8333, mean 0.7604), arm `llama3_2` **INCOMPLETE** (54/99 calls, 51 ok / 3 non-retryable `TimeoutError`, 4/4 generations, no `result.json`, driver exit 4). The gate ships closed again (`E16_AUTHORIZATION_GRANTED = False`) and this sheet never resumes an incomplete batch; the **§25 recovery sheet is PREPARED / NOT AUTHORIZED / NOT EXECUTED (0 calls)**, so cross-model claims remain unavailable under validity rule 7. Reconciliation: `results/final/real_world_audit/remediation/01_e16_provenance_reconciliation.md`.

> **B3A split note (2026-09-28, execution-safety correction):** the instruction that prepared E5–E11 calls that combined batch **B3**; the Batch column above keeps the earlier draft labels (B2 = E5–E8, B3 = E9–E11) instead of being silently rewritten — both labels are recorded side by side in `docs/authorization.md` (§13 superseded, §14 executable). The batch was then split: **B3A Group A = 9 executable arms** (E5 ×2, E6, E7 arm B, E9 rate 0.4, E10 elite 0/2, E11 pop 2/6) with ceiling **685** provider calls and expected **513** — the worst case of everything B3A can authorize; **Group B = 5 reuse arms** whose E5 control artifacts are **MISSING** (0 reusable controls exist today), each needing its own later authorization (0 calls after an exact fingerprint match, otherwise up to 375, cumulative 1060 — **never inside the 685**); **E8 excluded and BLOCKED** (still in this plan as unperformed; the engineering prerequisite was **met later on 2026-09-28** — preservation IMPLEMENTED + TESTED, EMPIRICALLY UNVERIFIED — but E8 has no authorization sheet, so nothing runs). **Execution update (2026-09-28, later the same day):** the §14 string was typed in-session, verified byte-identical (sha256 `7cc245cc…`), the gate opened, and B3A ran: **8/9 Group A arms COMPLETED, `e11_pop_6` INCOMPLETE (`failure.json`), batch 387/685 calls, 0 failed calls in every completed arm**, Group B and E8 untouched; gate restored to `B3A_AUTHORIZATION_GRANTED = False` after the session. Pre-flight after execution: **14 PASS / 0 FAIL**; safe suite **617 passed**; 24/24 protected artifacts md5-identical. **Recovery update (2026-09-28, later the same day):** the incomplete `e11_pop_6` arm was recovered under `docs/authorization.md` §15 after a byte-identical in-session confirmation — 1 new provider call, `result.json` **`COMPLETED_VIA_RECOVERY`**, combined **73/111**, attempt-1 artifacts byte-identical, gate closed again afterwards. **Group B reuse-readiness verification (2026-09-28, preparation only — zero provider calls, zero writes):** for every B3 study the needed control is **available**: E5 none-vs-random (`e5_arm_a`, `e5_arm_b` COMPLETED), E6 random-vs-LLM-guided (control `e5_arm_b`), E7 mutation-only-vs-crossover (control `e5_arm_b`), E9 mutation-rate study (controls `e5_arm_a` for rate 0.0, `e5_arm_b` for rate 0.2), E10 elitism study (control `e5_arm_b` for elite 1), E11 population-size study (control `e5_arm_b` for pop 4) — each of the five Group B arms re-verified REUSABLE (§16.1 table) and finalization **executed under §16 the same day** after a byte-identical in-session §16.4 confirmation (read-only, **0 new calls**, 5/5 arms FINALIZED by in-place reference; §16.5 record). **E8 §17 EXECUTED (2026-09-28) — NON-TRIGGERING** (diversity 0.75, 0 immigrants); **§18 follow-up later EXECUTED (seed 43, 2026-09-28) and §19 follow-up EXECUTED (seed 44, 2026-09-30) / both COMPLETED** — same non-triggering outcome in both; original E8 results preserved; old `e8_arm_b` BLOCKED; B4 analysis ran as E12 (2026-09-29, 0 new calls).

> **E13 target clarification (2026-09-29, recorded BEFORE any E13 execution):** E1's artifact (`results/final/e1_research_fresh/result.json`) does **not persist evolved genomes** — `research.py` records only `record_best_genomes: true` and no `best_genome` dicts; the only exact genome it carries is the manual baseline. The three final evolved elites were **reconstructed offline** from lineage/elitism evidence (`fitness_progression` + deterministic `PopulationFactory(seed, temperature 0.0–1.0, model qwen2.5:1.5b)`): seed 42 → `direct/concise/self_check/0.24`; seed 43 → `plan_first/concise/self_check/0.6`; seed 44 → `plan_first/concise/none/0.12`. All three **tie at final fitness 0.5556** (stdev 0.0) and **no fitness tie-break rule exists** in the record; the manual baseline (0.6111) outscored them but is not an evolved genome and is **not eligible** for E13. Because E13's planned budget (~55 = 3×18 + 1 probe) specifies **one** genome re-evaluated k=3 times, E13 pre-specifies the **seed-42 primary evolved elite** (`direct/concise/self_check/0.24`, model `qwen2.5:1.5b`, system prompt `"You are a coding assistant."`) as its single deterministic target. This is an **E13 design clarification — not an existing rule in earlier documentation, and not a claim that seed 42 was empirically superior** (it only follows E1's primary-run convention; its fitness ties the other two). The target is **reconstructed evidence, not a persisted E1 genome artifact**; this limitation is repeated in `docs/authorization.md` §20, in the E13 artifact, and in any E13 report. E1's `result.json`, caches, and all E1/E8 artifacts remain byte-identical.

**Totals (measured):** **1,720 provider calls for E0–E15** (measured 2026-09-30) — the exact sum of `budget_used_calls` across the 27 completed `result.json` artifacts under `results/final/`; **+102 for E16** (48 arm `qwen1_5b` + 54 arm `llama3_2`, measured 2026-10-06) = **1,822 total**. The earlier plan-time estimate was ~1,909 (E0–E15 at the ceilings/expectations in the table above); call it the *estimate*, and 1,720 the *measured* figure. E16's 102 calls are reported separately because one arm is incomplete; per-scope reconciliation: `results/final/real_world_audit/remediation/01_e16_provenance_reconciliation.md`. Latency scenarios at 2/5/12 s per call ≈ 1.1 / 2.8 / 6.9 hours total for completed experiments. Hardware: i5-6200U (4 threads), ~1.4 GiB RAM available, 411 GB disk free, no GPU; one model resident at a time (`qwen2.5:3b` ≈ 1.9 GB preferred; `llama3.2:3b` ≈ 2.0 GB alt).

**E0 completed artifact note (2026-09-22):** `results/final/e0_calibration/result.json` records authorization.granted=true, 12/0 calls, budget 12/20, diversity 1.0 (n=2), lineage initial-only, tokens available=true, latency aggregates, fitness 0.8333… used solely as a calibration smoke value. Do not pool with research results or cite as improvement evidence.

**Shared controls:** E3 manual baseline and generation-0 populations are reused across analyses — never re-billed. Historical `results/research_result.json` (54 calls, `oc/big-pickle`) is context only — **never pooled** with new results.

**Tool usage:** **NOT EVALUABLE** — no tools exist in the genome, prompts, or executor. Documented as out of scope (A12).

**Cost convention:** `provider_monetary_cost: not_applicable_local_ollama`; `local_execution_cost: not_measured`; report wall-clock only (A11).

### Validity Rules (apply to every E-row)

1. Single seed ⇒ descriptive claims only; no significance tests.
2. Never mix T6 and T18 within a comparison.
3. Never share cache files across compared arms or seeds.
4. Negative and 0.0 results stay in the record — never discarded.
5. Each batch needs fresh per-session authorization; old approvals do not carry forward.
6. Local Ollama only; no cloud/paid fallback.
7. Cross-model claims require E16 after the second model is installed and authorized.
8. Pilot fitness 0.0 is not evidence for or against improvement.
9. Historical `research_result.json` is never pooled with new runs.
10. Token-usage fields are `available=false` until verified present on the live path — never estimated.
11. All experiment artifacts record provider, model, benchmark id (path + SHA-256), seeds, pop/gens, mutation/crossover/diversity/elitism config, guardrails, and authorization record.

---

## Methodological Limitations

Synthesized from the run record; the exhaustive list (including unavailable evidence) is `results/final/final_research/LIMITATIONS_AND_UNAVAILABLE.md`.

1. **Sample size.** Every arm is a single seed except E1 (3 seeds, via recovery) and E13 (k=3 repetitions of one genome). No significance test is valid; all conclusions are descriptive.
2. **Trigger starvation.** The diversity-preservation mechanism never fired across three replications, so RQ-S4/EXP-D is unanswered — not "answered negatively".
3. **Model coverage.** One local model (`qwen2.5:1.5b`) on one endpoint for every completed experiment. E16 (cross-model) is **PARTIALLY EXECUTED** (§24: `qwen1_5b` COMPLETED 48/99, `llama3_2` INCOMPLETE 54/99; §25 recovery prepared, not authorized, not executed); until both arms complete, no claim generalizes beyond this model.
4. **Cache coupling.** Heavy caching (e.g. E15: 157 hits / 84 misses) means "calls used" understates nominal population×generation work; comparisons of raw call counts across experiments are not meaningful.
5. **Category coverage.** E1/E2/E4 ran T18 (all 6 categories); most ablation arms ran T6 (one task per category). Cross-experiment fitness values are not comparable across task sets.
6. **Non-randomness of failures.** One historical failed call (E1) and one non-retryable timeout (E4 attempt 1, E11 pop-6 attempt 1) were preserved as evidence; they were not silently retried away.
7. **Cost model.** The provider is local Ollama: `provider_monetary_cost` is `not_applicable_local_ollama`, `local_execution_cost` is `not_measured`; only wall-clock, tokens where available, and call counts are reported.
8. **Baseline integrity.** `research_result.json` (historical mock-era artifact) is never pooled with the live runs; `results/research_smoke_result.json` is a byte-identical duplicate of it by design.
9. **Observational analyses only.** E12 (efficiency) and E14 (ablation) analyze or vary single factors within one configuration; neither is a controlled multi-factor study.
10. **RQ1 conclusion is negative.** No arm produced a reproducible improvement over the manual baseline (0.6111); the correct report is "not demonstrated", not "evolution works" or "evolution fails".
