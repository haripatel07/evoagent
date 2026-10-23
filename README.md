# EvoAgent

> Evolutionary Optimization Framework for AI Agent Configurations

EvoAgent is a research framework that asks whether AI-agent configurations can be improved by evolutionary computation instead of manual tuning. An agent configuration is encoded as a **genome** (model, system prompt, planning/reasoning/verification strategy, temperature), candidate genomes are scored against deterministic benchmark tasks, and the population evolves through selection, mutation, crossover, and elitism.

The framework has two execution modes:

- **Deterministic (default).** A `MockExecutor` runs the whole pipeline offline with a fixed seed. This is what the test suite and the default experiment use; it makes no network calls and reproduces byte-identical results.
- **Real LLM (optional, guarded).** An `LLMExecutor` talks to any OpenAI-compatible endpoint (local Ollama by default) behind a guardrail stack: per-run call budget, retries, response caching, timeout override, and execution statistics. Real-LLM runs require explicit per-session authorization and are never required by the tests.

---

## Project Information

| Field | Details |
|---|---|
| Project Type | Minor Project (B.Tech AI & ML) |
| Academic Year | 2026–27, 7th Semester, AIML401 |
| Reviews | Review 1: 22 Aug 2026 · Review 2: 19 Sep 2026 · Review 3: 24 Oct 2026 |
| Research status | Complete, with documented limitations (see below) |

---

## Problem Statement

Modern AI agents depend on manually chosen configurations — system prompts, planning strategies, reasoning strategies, verification strategies, and model parameters. Finding a good combination means running trials by hand.

EvoAgent asks:

> Can evolutionary optimization automatically discover better AI-agent configurations by evaluating and evolving a population of candidate agents?

---

## Architecture Overview

```text
Benchmark Tasks
      |
      v
Population (agent genomes)
      |
      v
Executor
  +-- MockExecutor   deterministic; default for tests and reproducibility
  +-- LLMExecutor    real provider, optional, guarded
          |
          +-- guardrail stack (outer -> inner):
              RetryingLLMClient -> CachingLLMClient
              -> BudgetedLLMClient -> OpenAICompatibleClient
      |
      v
Evaluator   deterministic TaskScoring: exact / accepted / contains / json_keys
      |
      v
Fitness     mean task score, normalized 0.0 - 1.0
      |
      v
Tournament selection -> Mutation -> optional Crossover -> Elitism
      |
      v
Next generation (repeat)
```

Design points worth knowing:

- **One executor interface.** `MockExecutor` and `LLMExecutor` both implement `AgentExecutor`, so the evaluator, fitness calculation, and evolution engine are identical in both modes.
- **Deterministic scoring.** Fitness comes from explicit scoring contracts embedded in the benchmark YAML — no LLM-as-a-judge, no network, no semantic similarity. Identical outputs always produce identical scores.
- **Guardrails stack outward.** A failed call is never cached, so retries always issue a real provider attempt; cache hits consume no budget; budget exhaustion is raised *before* a provider call is made and is not retryable.
- **Fail-closed experiment drivers.** Each research driver writes `config.json` before any provider call, updates `state.json` per phase, writes `result.json` only after execution statistics validate, and writes `failure.json` (never a `result.json`) on an honest failure.
- **Frozen artifacts.** The Review 1 benchmark and result are pinned by checksum and enforced by tests; later benchmarks are additive.

Full detail: [`docs/architecture.md`](docs/architecture.md).

---

## Major Capabilities

| Capability | Where |
|---|---|
| Genome, population, selection, mutation, crossover, elitism, evolution engine | `src/evoagent/evolution/` |
| Agent abstraction + mock/LLM executors | `src/evoagent/agents/` |
| Provider client, budget/cache/retry/latency/token guardrails | `src/evoagent/llm/` |
| Deterministic evaluation and fitness | `src/evoagent/evaluation/` |
| Benchmark loading + scoring contracts | `src/evoagent/benchmarks/` |
| Experiment runners (deterministic, smoke, research, baselines, ablation, robustness) | `src/evoagent/experiments/` |
| Read-only result dashboard (localhost, GET-only) | `src/evoagent/dashboard/` (API) + `frontend/` (UI) |
| ConfigRouter: per-prompt configuration routing on IFEval (executed 2026-10-23) | `src/evoagent/routing/` + `scripts/run_router_{experiment,reduced}.py` |
| Bounded repository diagnosis/patch scaffolding (no arbitrary code execution) | `src/evoagent/repo/` |
| 4 benchmark suites: Review 1 (5, frozen), smoke (2), research (18), code/AI (10) | `benchmarks/` |

Benchmarks are additive and id-disjoint; nothing later may alter `benchmarks/review1_tasks.yaml`.

---

## Setup

Requirements: Python 3.11+, Git, a virtual environment. No API key, network access, or LLM provider is needed for the default workflow or the test suite.

```bash
git clone <repository-url>
cd evoagent

python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate

pip install -e ".[dev]"        # library + pytest (the only extras the test suite needs)
# optional: pip install -e ".[dev,plot]"   # adds matplotlib for scripts/plot_review1_results.py
```

---

## Running Tests

```bash
pytest -q --ignore=tests/repo/test_evaluation.py
```

```text
1204 passed
```

The `--ignore` flag works around one pre-existing, documented collection issue: `tests/repo/test_evaluation.py` shares the module basename `test_evaluation` with `tests/evaluation/test_evaluation.py`, so pytest reports an import-file mismatch. The test file itself is valid and is left in place.

Always verify the count by running the suite — it has grown with each phase (251 → 310 → 348 → 427 → 514 → 617 → 722 → 845 → 871 → 881 → 910 → 928 → 933 → 946 → 947 → 1062 → 1079 → 1081 → 1094 → 1168 → 1199 → 1202 → 1204, verified 2026-10-23).

The suite covers genome and population behavior, benchmark loading and scoring, the evolution engine, execution guardrails (budget/cache/retry/stats), every experiment runner, the offline CLI (`eval | analyze | demo | run`), and the dashboard — all with deterministic fakes and stubs, with zero external calls.

---

## Running the Deterministic Experiment

```bash
python -m evoagent
```

Expected output (seed 42, population 10, 5 generations, 5 tasks):

```text
Generation 0: best=0.80, average=0.16
Generation 1: best=0.80, average=0.24
Generation 2: best=1.00, average=0.42
Generation 3: best=1.00, average=0.70
Generation 4: best=1.00, average=0.80

Best fitness achieved: 1.00
Results saved to results/review1_result.json
```

Other safe, network-free commands:

```bash
python scripts/plot_review1_results.py       # fitness chart -> results/fitness_progression.png (needs: pip install -e ".[plot]")
python scripts/analyze_research_results.py   # read-only analysis of research artifacts
python -m evoagent.dashboard.api_server      # read-only dashboard: API + UI (localhost, GET only)
```

---

## Running the Dashboard

The dashboard is a read-only view of the experiment artifacts under `results/final/`. It has a
single supported path: a small GET-only JSON API that also serves the built React UI.

```bash
npm --prefix frontend install       # once (installs React, Vite, TypeScript)
npm --prefix frontend run build     # type-check + production bundle -> frontend/dist/
npm --prefix frontend test          # 27 unit tests over the pure helpers (vitest)
python -m evoagent.dashboard.api_server     # http://127.0.0.1:8765/
```

During frontend development the Vite dev server proxies `/api` to the same Python server:

```bash
python -m evoagent.dashboard.api_server &   # API on :8765
npm --prefix frontend run dev               # UI on :5173 with /api proxied
```

Every page reads live from the API — overview, experiment table and detail, research questions,
comparison, evidence inventory and system info. Nothing is written, no experiment is run, and a
field that was never recorded renders as **Not recorded** rather than a guessed number.

---

## Repository Structure

```text
evoagent/
├── README.md                 # this file — orientation and quick start
├── context.md                # maintainer/developer context (architecture, status, rules)
├── WORKLOG.md                # chronological engineering history (2026-08-17 -> 2026-09-30)*
├── context(1).md             # original project context, preserved verbatim*
├── pyproject.toml            # package metadata, dependencies, pytest config
│
├── src/evoagent/             # library code
│   ├── agents/               #   genome, agent config, mock + LLM executors, prompts
│   ├── benchmarks/           #   task model and YAML loader
│   ├── evaluation/           #   deterministic evaluator and fitness
│   ├── evolution/            #   population, selection, mutation, crossover, engine
│   ├── experiments/          #   experiment configs and runners (E0-E15, pilots, baselines)
│   ├── routing/              #   ConfigRouter: features, pool, tree, report, demo app
│   ├── llm/                  #   provider client + budget/cache/retry guardrails
│   ├── dashboard/            #   read-only API + content (serves frontend/dist)
│   ├── repo/                 #   bounded repository diagnosis/patch scaffolding
│   ├── __main__.py           #   `python -m evoagent [demo|run|eval|analyze]` (offline CLI)
│   ├── smoke.py, real_llm.py, pilot.py   # CLI entry points (require authorization)
│
├── frontend/                 # React + TypeScript dashboard UI (Vite build -> frontend/dist)
│   └── src/                  #   pages, charts, hash router, read-only API client
│
├── scripts/                  # experiment drivers and offline preflight checks
│   ├── run_e*.py             #   gated experiment drivers (authorization flags default False)
│   ├── preflight_e*.py       #   offline / GET-only readiness checks
│   └── plot_review1_results.py, analyze_research_results.py
│
├── tests/                    # pytest suite (agents, benchmarks, evaluation, evolution,
│                             #   llm, experiments, dashboard, repo)
│
├── benchmarks/               # review1 (frozen) / smoke_llm / research / code_ai tasks
│                             #   + ifeval_train / ifeval_test / gsm8k_150 (verifiable)
├── docs/                     # architecture, experiment, authorization, review material
│   ├── PROJECT_PLAN.md       #   7-day engineering plan (closed 2026-10-11)
│   ├── CASE_STUDY_RESULTS.md #   honest status + numbers for the IFEval/GSM8K case study
│   ├── ROUTER_RESULTS.md     #   ConfigRouter measured results (executed 2026-10-23)
│   └── PACKAGE_MANIFEST.md   #   what is in this package and where to start
│
└── results/
    ├── final/                # E0-E15 experiment artifacts (result/config/state/failure)
    │   └── final_research/   # final synthesis, status matrix, limitations, integrity audit
    ├── review1_result.json   # frozen Review 1 result (protected artifact)
    ├── router/               # ConfigRouter split, portfolio, router, report, meta
    └── ...                   # historical and pilot artifacts
```

\* `WORKLOG.md` and `context(1).md` ship in the submitted package but are **intentionally gitignored** (`.gitignore`) — they are local evidence files, not part of the git-tracked source tree. `frontend/node_modules/` and `frontend/dist/` are ignored build/dependency directories; everything else listed above belongs in the tracked source tree.

---

## Reproducing the Supported Experiments

Everything below runs offline with no provider access:

| What | Command |
|---|---|
| Review 1 deterministic run | `python -m evoagent` (same as `python -m evoagent demo`) |
| Offline CLI | `python -m evoagent {demo,run,eval,analyze}` (mock executor / read-only; no provider calls) |
| Fitness chart | `python scripts/plot_review1_results.py` (requires the optional `[plot]` extra — `pip install -e ".[plot]"`) |
| Research artifact analysis | `python scripts/analyze_research_results.py` |
| Test suite | `pytest -q --ignore=tests/repo/test_evaluation.py` |
| Dashboard UI | `npm --prefix frontend run build && python -m evoagent.dashboard.api_server` |

Real-LLM experiments (E0–E15) were executed under per-batch authorization against a local Ollama instance. Their drivers are retained for reproducibility, but **every driver ships with its authorization gate set to `False` and an empty in-session confirmation slot**, and refuses to run until the exact sheet string is typed again in the executing session (asserted for every driver by `tests/experiments/test_driver_gates.py`). Re-running them is therefore not a copy-paste operation, by design:

- Authorization protocol and confirmation records: [`docs/authorization.md`](docs/authorization.md)
- Experiment methodology, matrix, and status: [`docs/experiment.md`](docs/experiment.md)
- Raw evidence for every completed experiment: `results/final/`

---

## Research Status

Research is **E0–E15 complete; E16 partially executed; documented limitations**. Every experiment in the planned E0–E16 matrix has evidence in `results/final/`: E0–E15 are COMPLETED, and **E16 was authorized in-session and executed on 2026-10-06** (`docs/authorization.md` §24, confirmation string SPENT) with one arm completed and one arm incomplete. The §25 recovery sheet is **PREPARED / NOT AUTHORIZED / NOT EXECUTED**.

**Completed — all EXECUTED / COMPLETED (evidence in `results/final/`):**

| Experiment | Scope |
|---|---|
| E0 | instrumentation calibration |
| E1 | primary research protocol (3 seeds, completed via recovery) |
| E2 (static baseline) | manual-design reference point |
| E4 (random search) | equal-budget baseline |
| E5–E11 | ablation arms: mutation rate, LLM-guided mutation, crossover, elitism, population size |
| E8 (diversity preservation) | plus two replications (seeds 43, 44) — trigger never fired |
| E12 | efficiency analysis (analysis-only, 0 new calls) |
| E13 (robustness) | k=3 re-evaluations × T18 |
| E14 (gene ablation) | control + 4 frozen-gene arms |
| E15 (10-generation) | 10 generations on T6 |

**Total provider calls:** 1,822 — 1,720 across the 27 completed E0–E15 `result.json` artifacts, plus 48 (E16 arm `qwen1_5b`, COMPLETED) and 54 (E16 arm `llama3_2`, INCOMPLETE, recorded in its `failure.json`). Per-scope reconciliation: [`results/final/real_world_audit/remediation/01_e16_provenance_reconciliation.md`](results/final/real_world_audit/remediation/01_e16_provenance_reconciliation.md).

**Headline findings (all descriptive; single-seed unless noted):**

- **RQ-1 (evolution vs. manual design):** not demonstrated. E1 evolved mean 0.5069 vs. manual baseline 0.6111 (3 seeds, via recovery). E4 random search best 0.6111, mean 0.5239. No arm produced a reproducible, statistically backed improvement.
- **RQ-S4 (diversity preservation): unanswered.** The `diversity < 0.5` trigger never fired across three documented replications (seeds 42/43/44), so the mechanism was implemented but never exercised.
- **RQ-S7 (fitness stability):** E13 measured R = 0.9358 over k=3 re-evaluations of one reconstructed genome; 17/18 tasks identical across repetitions. Descriptive only.
- **E12 efficiency:** 1,546 calls analyzed across 23 artifacts (1,720 across all E0–E15); per-call latency 1.2 s – 51.2 s; token totals under cache-ON are unreliable by a documented mechanism.
- **E14 ablation:** all five arms reached best fitness 0.8333; final-generation means ranged 0.5833 (verification frozen) to 0.8333 (control). No gene is claimed to be "important."
- **E15:** best fitness 0.8333 flat from generation 0; diversity declined 1.0 → 0.75; 0 immigrant events.

**Partially executed:** **E16 (cross-model)** — the alternative second model (`llama3.2`, 2.02 GB) was pulled on 2026-10-06 with explicit user approval, and the batch was authorized and run the same day under `docs/authorization.md` **§24** (confirmation string SPENT; gate `E16_AUTHORIZATION_GRANTED` is closed again and ships `False`). Arm `qwen1_5b` **COMPLETED** (48/99 calls, best 0.8333, mean 0.7604); arm `llama3_2` is **INCOMPLETE** (54/99 calls used, 51 ok / 3 non-retryable `TimeoutError`, 4/4 generations, no `result.json`); the driver exited 4. The **§25** recovery sheet is **PREPARED / NOT AUTHORIZED / NOT EXECUTED**, 0 provider calls, and its confirmation string has never been typed. Cross-model conclusions remain unavailable until that recovery executes under a fresh in-session authorization (validity rule 7).

**Not claimed:** no statistical significance tests were run, no improvement over baseline is asserted, and no result is presented as generalizable beyond the tested configuration (local Ollama `qwen2.5:1.5b`, single seed per experiment).

---

## IFEval / GSM8K Case Study (2026-10-09 → 2026-10-11)

A second, benchmark-based phase added standard verifiable benchmarks and a pre-registered
multi-seed case study on top of the E0–E16 work:

- **Benchmarks:** IFEval (400 train / 141 held-out test) and GSM8K (150), ingested by
  `scripts/ingest_ifeval.py` / `scripts/ingest_gsm8k.py` into `benchmarks/*.yaml`.
- **Scorers:** vendored official IFEval checkers (`src/evoagent/evaluation/ifeval/`,
  834/834 constraints exercised, 832 byte-identical to upstream, deviations documented)
  plus a numeric-exact-match mode — 46 new scorer tests.
- **Infrastructure:** bounded ThreadPool evaluation (`EvolutionEngine.max_workers`),
  seed-keyed per-generation minibatch fitness, early-stop on flat generations, stdlib-only
  statistics module (`src/evoagent/experiments/stats.py`: bootstrap CIs, Wilson CI, paired
  bootstrap), thread-safe cache/budget, timeout-as-retryable.
- **Pilot result (complete):** naive prompt beats chain-of-thought on both benchmarks for
  `qwen2.5:1.5b` — IFEval mean 0.45 vs 0.24, strict 0.36 vs 0.14; GSM8K 0.12 vs 0.04.
- **Case study: INCOMPLETE, honestly reported.** 1 of 3 evolve arms finished (seed 42,
  8 generations, evolution never exceeded its naive seed); controls partial; held-out
  evaluation never run; **no primary claim tested either way**. Root causes diagnosed
  (search-space conformance defect, 128-token truncation, minibatch noise).

**Authoritative status and numbers:** [`docs/CASE_STUDY_RESULTS.md`](docs/CASE_STUDY_RESULTS.md).
No number in this README or that document was altered to support a claim.

Authoritative sources:

| Topic | Document |
|---|---|
| RQ-by-RQ evidence synthesis | [`results/final/final_research/RQ_EVIDENCE_SYNTHESIS.md`](results/final/final_research/RQ_EVIDENCE_SYNTHESIS.md) |
| Integrity audit (checksums, tests, provenance) | [`results/final/final_research/INTEGRITY_AUDIT.md`](results/final/final_research/INTEGRITY_AUDIT.md) |
| Experiment status matrix (CSV) | [`results/final/final_research/EXPERIMENT_STATUS_MATRIX.csv`](results/final/final_research/EXPERIMENT_STATUS_MATRIX.csv) |
| IFEval/GSM8K case study status | [`docs/CASE_STUDY_RESULTS.md`](docs/CASE_STUDY_RESULTS.md) |
| ConfigRouter measured results | [`docs/ROUTER_RESULTS.md`](docs/ROUTER_RESULTS.md) |
| Package manifest (start here as a reviewer) | [`docs/PACKAGE_MANIFEST.md`](docs/PACKAGE_MANIFEST.md) |

---

## Review 3 — ConfigRouter (2026-10-23)

Per-prompt configuration routing on IFEval: a depth-3 decision tree over
instruction-text features selects one of four a-priori agent configurations. The
claim, split and verdict rule were frozen in `docs/ROUTER_PLAN.md` before any
run; the reduced design is `docs/authorization.md` §26.4.

**Measured (held-out test, n = 141):** best-fixed 0.2908, dynamic (router)
0.2979 (+0.0071; 95% CI [-0.0638, +0.0780]; McNemar p = 1.0000; W/L/T
15/14/112), uniform-random 0.3617, oracle 0.4894 → pre-registered verdict
**INCONCLUSIVE**. The dev-selected configuration was the worst of the four on
test, so selection on 70 dev tasks did not generalize. **No claim is
established.**

Artifacts: `results/router/`; write-up `docs/ROUTER_RESULTS.md`; evidence page
`#/router`; live demo `#/demo` (separate demo server on port 8770; start both
with `./scripts/demo_review3.sh` — the demo is plumbing, not evidence);
presentation pack `docs/REVIEW3_PRESENTATION.md`.

---

## Limitations

**Methodological**

- Single seed per experiment (E1 used three, but recovered) ⇒ descriptive claims only; no significance testing, no generalization.
- Task sets are small (T6 subset / T18 full research benchmark) and synthetic; they measure fitness variation, not real software-engineering skill.
- Fitness is output correctness under deterministic scoring, not a comprehensive quality metric.
- The genome has six parameters (four mutable); tool usage is not evaluable because no tool layer exists.
- ConfigRouter's pre-registered effect was **not established**: +0.0071 accuracy on 141 test tasks with a 95% CI that includes zero; the router is not shown to beat the dev-selected fixed configuration.
- No repository-level execution: the code/AI benchmark is a capability probe, and generated code is never executed.

**Evidence that does not exist**

- Diversity preservation was never triggered (RQ-S4 unanswered).
- Cross-model generalization (E16) is **only partially executed** (`docs/authorization.md` §24, 2026-10-06): arm `qwen2.5:1.5b` completed (48 calls), arm `llama3.2` is incomplete (54 calls, no `result.json`), and the §25 recovery is prepared but **not authorized and not executed** (0 calls) — so no claim generalizes beyond `qwen2.5:1.5b`.
- Phase 6B/6C result artifacts are cache-only (`successful_calls: 0`) and are not evidence of a live run.
- E1 historical latency/tokens are not reconstructable; wall-clock spans for E0/E1 are unavailable; token totals under cache-ON are unreliable.

**Operational**

- Local Ollama only; no cloud or paid provider is permitted.
- Monetary cost is not applicable; local execution cost was not measured.
- Real-LLM execution requires fresh per-session authorization; gates ship closed.

Full list: [`results/final/final_research/LIMITATIONS_AND_UNAVAILABLE.md`](results/final/final_research/LIMITATIONS_AND_UNAVAILABLE.md).

---

## Reading Order for Reviewers

1. `README.md` — this file
2. [`docs/architecture.md`](docs/architecture.md) — how the system is built
3. [`docs/experiment.md`](docs/experiment.md) — methodology, experiment matrix, statuses
4. [`results/final/final_research/RQ_EVIDENCE_SYNTHESIS.md`](results/final/final_research/RQ_EVIDENCE_SYNTHESIS.md) — what the evidence supports
5. [`results/final/final_research/INTEGRITY_AUDIT.md`](results/final/final_research/INTEGRITY_AUDIT.md) — what was verified unchanged
6. `results/final/` — raw per-experiment evidence

---

## Team and License

Team size: 3. Member details and division of responsibility are maintained separately for academic submission.

Developed as an academic minor project; no license is asserted beyond academic use.
