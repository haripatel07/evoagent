# Review 1 Demo Runbook

> **Provenance note (2026-09-30):** this runbook demonstrates the deterministic Review 1 path. Step 2's expected count was updated from 348 to 845 after the final research sweep and to 871 after the single-dashboard quality pass (2026-10-01) and to 881 after the driver-gate hardening pass (2026-10-06) and to 910 after the E16 preparation pass (2026-10-06) and to 947 after the 2026-10-09 truth-reconciliation + evaluator-versioning pass and to 1062 after the 2026-10-11 IFEval/GSM8K benchmark case-study pass and to 1081 after the 2026-10-11 CLI (`eval|analyze|demo|run`) pass and to 1094 after the 2026-10-12 dashboard Case Study page pass and to 1168 after the 2026-10-18 ConfigRouter page and to 1199 after the same-day demo-track re-fit tests; no demo step was changed. Research (E0–E16) status is in `docs/experiment.md` and `results/final/final_research/`. **Update (2026-10-09):** E16 status reconciled from PREPARED / NOT AUTHORIZED / NOT EXECUTED to **PARTIALLY EXECUTED** (§24 authorized and spent 2026-10-06 — arm `qwen1_5b` COMPLETED 48/99, arm `llama3_2` INCOMPLETE 54/99, no `result.json`; §25 recovery prepared, not authorized, not executed); see `results/final/real_world_audit/remediation/01_e16_provenance_reconciliation.md`.


**Network-free and deterministic.** No NVIDIA, Ollama, or external LLM calls are made.

## Demo Sequence

### 1. Show project structure

**Command:**

```bash
ls evoagent/ src/evoagent/ tests/ benchmarks/ docs/ results/ scripts/
```

**Expected output:** Displays the repository top-level directories and the `src/evoagent/`, `tests/`, `benchmarks/`, `docs/`, `results/`, `scripts/` subdirectories.

**What to explain to the reviewer:** This is the standard project layout. The evolutionary code lives under `src/evoagent/`, benchmarks under `benchmarks/`, tests under `tests/`, and documentation under `docs/`. The `results/` directory holds experiment outputs.

---

### 2. Run the deterministic test suite

**Command:**

```bash
pytest -q --ignore=tests/repo/test_evaluation.py
```

**Expected output:**

```text
1204 passed
```

> `pytest -q` without the ignore flag raises a pre-existing, documented collection error in `tests/repo/test_evaluation.py` (module-basename collision with `tests/evaluation/test_evaluation.py`). The 1204 passing tests use deterministic fakes and stubs with zero external LLM calls. The count drifted across phases (251 → 310 → 319 → 329 → 336 → 348 → 372 → 400 → 427 → 514 → 617 → 677 → 845 → 871 → 881 → 910 → 928 → 933 → 946 → 947 → 1062 → 1079 → 1081 → 1094 → 1168 → 1199 → 1202 → 1204) and should always be verified by running the suite.

**What to explain to the reviewer:** All 1204 tests pass using deterministic fakes and stubs. Zero external LLM calls are made. The test suite covers: genome behavior, population generation, benchmark loading, execution, evaluation, fitness calculation, selection, mutation, elitism, the evolution engine, the experiment runner, the real LLM executor layer (with cache/budget/retry stubs), Phase 6B smoke experiment behavior, Phase 6C real-LLM experiment wiring, Phase 7A benchmark foundation (schema, all six categories, deterministic scoring modes, partial credit, benchmark integrity, Review 1 regression), Phase 7B code-capability benchmark (10 tasks / 8 categories, `code_ai` tags, deterministic discrimination, partial-credit and malformed-output scoring, cross-benchmark id integrity, Review 1 regression), Phases 9–11 (mutation strategies, diversity, repository scaffolding, dashboard/API), the Phase 12 pilot entry-point tests (12/12), the offline CLI (`eval | analyze | demo | run`), and the dashboard Case Study page (artifact-faithful pilot + evolution payload).

---

### 3. Show AgentGenome creation and validation

**Command:**

```bash
python3 -c "
from evoagent.agents.genome import AgentGenome
from evoagent.agents.agent import AgentConfig, Agent
from evoagent.agents.prompts import build_system_prompt, build_user_prompt
from evoagent.benchmarks.task import BenchmarkTask

# Create a genome
genome = AgentGenome(
    model='test-model',
    system_prompt='You are a coding assistant.',
    planning_strategy='direct',
    reasoning_strategy='concise',
    verification_strategy='none',
    temperature=0.0,
)

# Create agent config from genome
agent_config = AgentConfig.from_genome(genome)
agent = Agent(id='demo_agent', config=agent_config)

# Verify
print('Genome model:', genome.model)
print('Agent config model:', agent.config.model)
print('Planning strategy:', genome.planning_strategy)
print('Reasoning strategy:', genome.reasoning_strategy)
print('Verification strategy:', genome.verification_strategy)
print('Temperature:', genome.temperature)
print('System prompt:', genome.system_prompt)
"
```

**Expected output:**

```text
Genome model: test-model
Agent config model: test-model
Planning strategy: direct
Reasoning strategy: concise
Verification strategy: none
Temperature: 0.0
System prompt: You are a coding assistant.
```

**What to explain to the reviewer:** The `AgentGenome` is a pydantic `BaseModel` with 6 configurable genes (model, system_prompt, planning_strategy, reasoning_strategy, verification_strategy, temperature). `AgentConfig.from_genome()` derives a runnable configuration from the genome. The genome is provider-independent — it does not reference any specific LLM.

---

### 4. Show deterministic benchmark execution with MockExecutor

**Command:**

```bash
python3 -m evoagent
```

**Expected output:**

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

**What to explain to the reviewer:** This is the default Review 1 experiment using the `MockExecutor`. It demonstrates the complete evolutionary pipeline (population → executor → evaluator → fitness → selection → mutation → elitism → next generation) deterministically. The best fitness reaches 1.00 by Generation 2 and is preserved through elitism. The output is byte-for-byte reproducible.

---

### 5. Show experiment result JSON

**Command:**

```bash
python3 -c "
import json
with open('results/review1_result.json') as f:
    data = json.load(f)
# Show key metadata (no API keys)
meta = data.get('metadata', {})
print('Executor:', meta.get('executor'))
print('Has evaluations key:', 'evaluations' in data)
print('Best fitness:', data.get('best_fitness'))
print('Generations count:', len(data.get('generations', [])))
"
```

**Expected output:**

```text
Executor: MockExecutor
Has evaluations key: False
Best fitness: 1.00
Generations count: 5
```

**What to explain to the reviewer:** The Review 1 result JSON has no `evaluations` key (evaluation recording is opt-in and defaults off). The best fitness is 1.00. The experiment used 5 generations with population 10, seed 42. No external LLM calls were made.

---

### 6. Explain the real-LLM architecture without invoking the provider

**Command:** *No command needed — explain from source knowledge.*

**Explanation to the reviewer:** The real-LLM architecture flows through these layers:

1. **Agent** — created from a genome-derived `AgentConfig` (model, system prompt, strategies, temperature)
2. **LLMExecutor** — implements `AgentExecutor` interface; wraps the client in three stacking layers (outer → inner): `RetryingLLMClient` → `CachingLLMClient` → `BudgetedLLMClient` → raw `OpenAICompatibleClient`
3. **OpenAICompatibleClient** — standard-library (`urllib`) HTTP client for any OpenAI-compatible `/chat/completions` endpoint
4. **Provider** — configured via `EVOAGENT_LLM_BASE_URL` (default `http://localhost:11434/v1` for Ollama) and `EVOAGENT_LLM_MODEL`
5. **Evaluator** — compares the generated output against the expected benchmark output using deterministic `TaskScoring` contracts (`exact`, `accepted`, `contains`, `json_keys`); no LLM-as-a-judge, no network
6. **FitnessCalculator** — aggregates task-level evaluation results into an overall fitness score (mean of task scores, normalized 0.0–1.0)
7. **TournamentSelector** — selects stronger individuals using tournament-based selection with a deterministic `random.Random` instance
8. **GenomeMutator** — modifies genome parameters (categorical gene mutation + numerical temperature mutation) to produce new candidate agents
9. **Elitism** — preserves the highest-performing individual unchanged between generations

Key guardrails (Phase 6A):
- `max_calls` — hard cap on provider calls per run (default unlimited)
- `max_retries` / `retry_delay_seconds` — retry policy for transient failures (HTTP 408/429/5xx, `URLError`); permanent errors are not retried
- `use_cache` / `cache_path` — repeat-call cache with optional JSON write-through persistence; cache hits consume no budget
- `timeout_seconds` — per-run timeout override
- `LLMExecutor.execution_stats()` — reports `successful_calls`, `failed_calls`, `retries`, `cache_hits`, `cache_misses`, `budget_max_calls`, `budget_used_calls`, `budget_remaining`, and `budget_exhausted`

The default experiment and all deterministic tests use `MockExecutor`. Real LLM execution is optional, requires **explicit per-session user authorization** (`docs/authorization.md`) — which was first used successfully for the Phase 12 OpenCode pilot on 2026-09-22 — and is triggered via `python -m evoagent.smoke`, `python -m evoagent.real_llm`, or the Phase 12 pilot entry point with the appropriate local (Ollama) environment variables. Cloud/paid providers are forbidden.

---

### 7. Show Phase 8 protocol documentation

**Command:** *No command needed — point to the documentation.*

**Explanation to the reviewer:** The Phase 8 protocol lives in `src/evoagent/experiments/research.py` and its pure-metrice companion `src/evoagent/experiments/research_metrics.py`. Key components:

- `ResearchExperimentConfig` — defaults: research benchmark, seed 42, population 10, generations 5, one run; all parameters configurable
- `BaselineConfig` — fixed manual reference genome (strategy-neutral: `direct` planning, `concise` reasoning, no verification, temperature 0.0); documented comparison reference only
- `build_research_llm_guardrails()` — budget covers `runs × population × tasks × generations + tasks + probe + retry headroom` (the manual baseline is evaluated **once for the whole study**, not once per run — matching the current 669-call E1 design: `3·4·18·3 + 18 + 1 + 2 = 669`); `max_retries=2`; `use_cache=True`; `timeout_seconds=60`
- `run_research_experiment()` — orchestrates the full protocol: resolves model from `EVOAGENT_LLM_MODEL`, probes provider, runs evolutionary evolution, evaluates manual baseline, computes per-category analysis, improvement metrics, and repeated-run summaries
- `benchmark_identifier()` — combines filename + SHA-256 digest of file bytes for change detection
- `aggregate_per_category()` — returns per-category task count and mean score
- `compute_improvement_metrics()` — returns absolute and relative improvement (relative is `None` when initial score is 0)
- `summarize_runs()` — count, mean, and sample standard deviation via Python's `statistics` module only
- Evaluation recording is opt-in (`EvolutionEngine(record_evaluations=True)`); defaults off so deterministic Review 1 output stays byte-for-byte identical
- No statistical significance tests are used; no performance claim is made

The protocol enables rigorous, repeated research experiments comparing baseline, initial population, and evolved population on the Phase 7A/7B benchmarks. Metadata records experiment id, timestamp, benchmark identification, seed/run seeds, population size, generations, task count, model/executor identity, guardrail configuration, baseline configuration, fitness progression, and execution statistics. No secrets are persisted.

---

### 8. Explain NVIDIA validation history and limitations using existing artifacts only

**Explanation to the reviewer (no commands):** The EvoAgent framework was historically configured against the NVIDIA API with:

- `EVOAGENT_LLM_BASE_URL=https://integrate.api.nvidia.com/v1`
- `EVOAGENT_LLM_MODEL=nvidia/nemotron-3-nano-omni-30b-a3b-reasoning`
- `EVOAGENT_API_KEY=${NVIDIA_API_KEY}`

A direct NVIDIA API request was historically reported as returning `PHASE8_OK` (HTTP 200) and the `LLMExecutor.from_env()` chain also returned `PHASE8_OK`. However, a high-volume Phase 8 run (3 runs × 3 population × 18 tasks × 2 generations + baseline evaluations = 378 nominal provider calls, with 381 max_calls budget including 1 probe allowance + 2 retry headroom) experienced transient NVIDIA HTTP 503/429 errors. The pipeline correctly recorded 376 failed provider calls and rejected the run as incomplete — infrastructure validation only, **not** a completed research experiment.

The recorded smoke and real-LLM artifacts (`results/smoke_llm_result.json`, `results/real_llm_result.json`) are **cache-only** (`successful_calls: 0`, `cache_hits: 13`/`21`), so they must not be presented as evidence of live provider execution. Going forward, **no cloud or paid API (including NVIDIA) may be used**; only the local Ollama provider at `http://localhost:11434` may be used, under explicit per-session user authorization per run (`docs/authorization.md`) — the first such authorized run (Phase 12 pilot) completed on 2026-09-22.

The documentation explicitly states that no scientifically supported evolutionary improvement claim is currently established: "Phase 8 establishes the experimental infrastructure and validates real-LLM execution, but the available completed artifacts do not establish a research conclusion that evolution improves performance." The fixed seed controls only evolutionary randomness; LLM provider outputs are non-deterministic, so a fixed seed does NOT make a research run fully deterministic.

The one genuinely-executed live artifact is `results/research_result.json` (54 successful calls, `oc/big-pickle` @ `http://127.0.0.1:20128/v1`, population 2, seed 42, single run) — retained as historical evidence only.

---

### 9. Show Phase 8 documentation

**Explanation to the reviewer:** Point to `docs/experiment.md` §Phase 8 — Full Research Experiment (Reduced for Review 1) and §Experiment Configuration Reference. The documentation distinguishes the experiment configurations, the call-budget distinction (93 vs 381), the model/provider distinction, and the frozen-artifact distinction. The 381-call NVIDIA study was **not executed**; the cache-only artifacts are not live runs. No performance/improvement claims are made.

---

### 10. Conclusion

**Explanation to the reviewer:** The Review 1 demonstration shows a complete, deterministic evolutionary optimization framework that works entirely without external LLM calls. The architecture is sound, the tests pass (1199), and the documentation is accurate. The real-LLM layer is implemented and guarded; an authorized Phase 12 pilot completed on local Ollama (2026-09-22: 3/0 calls, fitness 0.0 — plumbing proof only). **Update (2026-09-30):** the research matrix E0–E16 has since been executed — E0–E15 COMPLETED (27 artifacts, 1,720 calls), E16 PARTIALLY EXECUTED (§24, 102 calls — arm `qwen1_5b` COMPLETED, arm `llama3_2` INCOMPLETE; §25 recovery prepared, not authorized, not executed), 1,822 calls total, RQ-S4 unanswered; see `docs/experiment.md` and `results/final/final_research/`. Infrastructure validation is distinct from scientific evidence of evolutionary improvement, and no improvement claim is made.

---