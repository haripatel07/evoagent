# Project Plan — EvoAgent Harness (7-Day Intensive)

**Status:** CLOSED 2026-10-11 — engineering track shipped (1081-test suite green, including
the `eval | analyze | demo | run` CLI); case
study stopped incomplete and honestly reported in [`CASE_STUDY_RESULTS.md`](CASE_STUDY_RESULTS.md)
(1 of 3 evolve arms complete, controls partial, held-out evaluation not run, no claim made)
**Date:** 2026-10-09 (opened) · 2026-10-11 (closed)
**Deliverable type:** Engineering artifact (primary) + research case study (secondary)  
**Constraint:** 8GB RAM / i5-6200U (2C/4T) / local models only (`qwen2.5:1.5b`, `llama3.2:3b`)

## 1. Goal

Transform EvoAgent from an audited educational study with no external consumer into a
**releasable, offline-first, auditable evaluation-and-evolution harness for local LLM
agent configurations**, demonstrated end-to-end by a sound multi-seed case study in the
sub-3B model regime.

Two graded tracks, both delivered:

1. **Engineering artifact** — `python -m evoagent` with `eval | analyze | demo | run`
   subcommands; IFEval + GSM8K adapters; native verifiable scorers; bounded-parallel
   batch evaluator; stdlib-only statistics; read-only dashboard; 900+ test suite kept green.
2. **Research case study** — pre-registered, 3-seed, budget-matched characterization of
   evolutionary prompt optimization on IFEval (primary) and GSM8K (confirmatory) across
   `qwen2.5:1.5b` and `llama3.2:3b`, including a cross-model transfer test.

## 2. Soundness floor (never cut)

3 seeds (42/43/44) · budget-matched random-search control · bootstrap CIs · both
benchmarks · both models + transfer · pre-declared protocol · honest reporting of
whatever wins (including "no difference").

## 3. Pre-registered claims

| Tier | Claim | Reported |
|---|---|---|
| **Primary** | Evolved config beats the default/naive config on IFEval strict, 3 seeds, CI | Always |
| Secondary | Evolved vs. strong hand-crafted prompt | Always |
| Secondary | Evolved vs. budget-matched random search | Always |
| Exploratory | Frozen winner transfers to `llama3.2:3b` with zero re-optimization | Always |

**No post-hoc claim switching.** The primary claim was chosen before any case-study call
was made.

## 4. Protocol (frozen before first case-study run)

| Parameter | Value |
|---|---|
| Search space | Genome: `model`, `system_prompt`, `planning_strategy`, `reasoning_strategy`, `verification_strategy`, `temperature` |
| Evolution | pop 6, gens ≤ 8, elite 1, tournament 3, mutation rate 0.2, early-stop when best fitness flat ≥ 2 gens |
| Mutation arms | `independent` (primary) + `llm_guided` (secondary arm) |
| Initial population | 2 hand-designed seeds + 4 generated |
| Fitness | IFEval minibatch of 12 per candidate, resampled per generation, seed-keyed |
| Control | Random search, budget-matched per seed |
| Final eval | Full held-out IFEval split (all 4 prompts); GSM8K-150 and 3b transfer on winner + baseline only |
| Token caps | 128 (IFEval) / 256 (GSM8K) |
| Timeouts | 45s (IFEval-1.5b) / 60s (GSM8K-1.5b) / 150s (3b) |
| Parallelism | Bounded ThreadPool(2) + `OLLAMA_NUM_PARALLEL=2` (validated on pilot) |
| Stats | Paired bootstrap (10k resamples), Wilson CI, stdlib only |

## 5. Compute budget

| Block | Calls | Est. hours |
|---|---|---|
| Pilot + baseline merged (Day 0) | ~150 | ~1 |
| Evolution 3 seeds | ~1,300 | ~4 |
| Random control 3 seeds | ~1,300 | ~4 |
| IFEval final 1.5b (4 prompts × 141) | 564 | ~1.5 |
| GSM8K confirmatory 1.5b (2 × 150) | 300 | ~2 |
| IFEval transfer 3b (2 × 141) | 282 | ~2 |
| GSM8K transfer 3b (2 × 100) | 200 | ~2 |
| **Total** | **~4,100** | **~8–13** |

One or two overnight blocks. Checkpoint-resume on crash; `state.json` rewritten per
generation; no-overwrite guards on all result paths.

## 6. Day-by-day

| Day | Foreground | Background | EOD deliverable |
|---|---|---|---|
| **0** | Ollama up; IFEval/GSM8K ingestion; `ifeval`/`numeric_em` scorers + checker-fidelity tests; ThreadPool evaluator + thread-safety tests; timeout/retry fix + tests; seed-in-cache-key | Pilot + baseline (~1h); validate `num_parallel=2` | Adapters verified; headroom measured |
| **1** | Stdlib stats module + tests; case-study drivers via `ArmSpec` + `benchmark_path` param; early-stop; gates | All 3 seeds + controls (~8h, one night) | Full evolution dataset |
| **2** | CLI subcommands + tests + entry point; final-eval driver | Final IFEval + GSM8K 1.5b (~3.5h) | Installable CLI; 1.5b finals |
| **3** | Report Ch. 3–5 (architecture, contracts, verification); `analyze` + figures | 3b transfer (~4h, overnight) | Design chapters; transfer data |
| **4** | Case-study chapter; README quickstart; release checklist; demo rehearsal | Buffer | Full draft |
| **5** | Report assembly; viva prep; dashboard check | Buffer | Submission package |
| **6** | Spare — reruns, polish | — | — |

## 7. Repo reuse map (built, not rebuilt)

| Component | Source |
|---|---|
| Evolution engine | `src/evoagent/evolution/*` (engine, factory, mutation, crossover, selection, result) |
| Executor + cache + budget + retry | `src/evoagent/agents/llm_executor.py`, `llm/*` |
| Batch/ArmSpec/gates | `src/evoagent/experiments/b3_batch.py` (+ additive `benchmark_path` param) |
| Dashboard discovery | `dashboard/registry.py` rglobs `results/final/**/result.json` — zero frontend work |
| Scorers | `evaluation/` — v1 frozen, v2 format-tolerant; new modes are additive branches |
| Benchmark loader | `benchmarks/loader.py` — new YAML drops in |
| Mock executor (demo mode) | `src/evoagent/agents/mock_executor.py` |
| Protected-artifact tests | `tests/experiments/*` — keep green all week |

## 8. New code (all small)

1. `scripts/ingest_ifeval.py`, `scripts/ingest_gsm8k.py` → `benchmarks/ifeval_tasks.yaml`, `benchmarks/gsm8k_tasks.yaml`
2. Scoring modes: `ifeval` (official constraint checker), `numeric_em` (#### extraction)
3. `src/evoagent/analysis/stats.py` — paired bootstrap, Wilson CI (stdlib only)
4. ThreadPool batch evaluator + lock around budget/cache
5. Timeout-as-retryable fix + phase-configurable timeouts
6. Seed in cache key
7. `python -m evoagent` subcommands: `eval | analyze | demo | run`
8. Case-study drivers (`scripts/run_case_study.py`) with gates + checkpoint-resume

## 9. Demo plan (10 min, zero live inference at eval time)

| Time | Surface |
|---|---|
| 0:00 | Dashboard `/` — audit discipline, 1,822-call ledger |
| 1:00 | `#/experiments` — historical + case-study arms in one list |
| 2:00 | Arm detail — fitness trajectory, calls vs budget, provenance |
| 3:00 | `#/questions` — RQ-CASE verdict |
| 4:00 | `python -m evoagent demo` — fast-forward evolution on MockExecutor (<1s) |
| 6:00 | `python -m evoagent eval` — cached CLI eval, JSON output, exit codes |
| 8:00 | `#/system` + test suite + protected artifacts |
| 9:00 | Honest verdict + limitations |

## 10. Hardware discipline

`OLLAMA_MAX_LOADED_MODELS=1` · `OLLAMA_NUM_PARALLEL=2` (validated) · `nice -n 10` for
background batches · one model resident at a time · browser closed during 3b runs ·
zram already active (7.2G) · checkpoint-resume so a crash costs a generation, not a night.

## 11. Exit criteria

- [ ] 900+ tests green including new adapter/scorer/stats/CLI/evaluator tests
- [ ] `python -m evoagent eval --help` works from a fresh clone in ≤ 3 commands
- [ ] Case-study runs discoverable in the dashboard with no frontend changes
- [ ] Primary + all secondary claims reported with CIs, whatever the verdict
- [ ] `frontend/dist` either committed or build documented in quickstart
- [ ] LICENSE + README + release checklist complete
- [ ] No historical artifact, authorization record, or audit output modified
