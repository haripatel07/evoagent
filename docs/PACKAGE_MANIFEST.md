# EvoAgent — Package Manifest

Final inventory of the submitted package: what is in it, what it does, how to run it, what is evidence, and what is deliberately absent.

- **Project:** EvoAgent — Evolutionary Framework for Autonomous Generation and Optimization of AI Agents (B.Tech AIML Minor Project, AIML401, AY 2026–27, team of 3)
- **Package state:** finalized 2026-10-01 after the full test sweep (871 passed) and evidence integrity check (125/125 protected files byte-identical); re-verified 2026-10-06 after the driver-gate hardening pass (881 passed, 24/24 md5-pinned artifacts byte-identical, see §8.1); re-verified again 2026-10-06 after the E16 preparation pass (910 passed, preflight 18/18, see §8.2); re-verified 2026-10-09 after the truth-reconciliation + evaluator-versioning pass (947 passed, 24/24 protected artifacts byte-identical, see §8.3); re-verified 2026-10-11 after the benchmark case-study + CLI pass (1081 passed, 4 warnings, see §8.4); re-verified 2026-10-12 after the dashboard Case Study page pass (1094 passed, 4 warnings); re-verified 2026-10-18 after the ConfigRouter pass (1168 passed, 4 warnings); updated 2026-10-18 after the demo-track re-fit test pass (1199 passed, 4 warnings); re-verified 2026-10-23 after the ConfigRouter evidence run (1199 passed, 4 warnings; verdict INCONCLUSIVE); re-verified 2026-10-23 after the demo-app smoke tests (1202 passed, 4 warnings); re-verified 2026-10-23 after the dashboard live-demo page (1204 passed, 4 warnings)
- **Git state:** branch `main`; the working tree holds the documented modifications of the packaging pass and the final quality pass (§7, §8) — nothing was committed by either pass
- **Research status:** E0–E15 **COMPLETED** (27 result artifacts, 1,720 provider calls); E16 **PARTIALLY EXECUTED** (`docs/authorization.md` §24, 2026-10-06 — arm `qwen1_5b` COMPLETED 48/99, arm `llama3_2` INCOMPLETE 54/99, no `result.json`; §25 recovery PREPARED / NOT AUTHORIZED / NOT EXECUTED, 0 calls); **1,822 provider calls total**; RQ-1 answered *not demonstrated*; RQ-S4 **unanswered**

---

## 1. Where to start

Read in this order:

1. [`README.md`](../README.md) — orientation, setup, commands, structure, research status.
2. [`CASE_STUDY_RESULTS.md`](CASE_STUDY_RESULTS.md) — honest status + numbers for the 2026-10-09/11 IFEval/GSM8K case study (read before quoting any case-study figure).
3. `results/final/final_research/RQ_EVIDENCE_SYNTHESIS.md` — the research questions and their evidence.
4. `results/final/final_research/INTEGRITY_AUDIT.md` — what was run, what was changed, what was verified.
5. [`docs/experiment.md`](experiment.md) — methodology, E0–E16 matrix, validity rules, methodological limitations.
6. [`docs/architecture.md`](architecture.md) — how the code is put together.
7. [`docs/authorization.md`](authorization.md) — the authorization protocol and every confirmation record (evidentiary; do not edit).
8. [`../PRESENTATION.md`](../PRESENTATION.md) — presentation outline, demo script, truthful Q&A pack.

---

## 2. Directory map

| Path | Contents | Count |
|---|---|---|
| `src/evoagent/` | library code (8 subpackages) | 87 files / 26,973 LOC |
| `frontend/` | read-only dashboard UI (React + TypeScript, Vite) | 27 files (21 source) |
| `tests/` | test suite (unit + experiment-documentation tests) | 68 files / 22,256 LOC |
| `scripts/` | authorized experiment drivers, preflights, audit and analysis tools | 43 files / 15,234 LOC |
| `docs/` | documentation (this file, plan, case-study results included) | 8 files |
| `benchmarks/` | task sets (Review 1 frozen, smoke, research T18, code/AI T10, IFEval train/test, GSM8K-150) | 7 YAML files |
| `results/` | all experiment artifacts and historical results | 192 files (157 under `results/final/`) |
| `README.md` | orientation and quick start | 369 lines |
| `context.md` | current-state maintainer context (architecture, status, rules) | 255 lines |
| `PRESENTATION.md` | presentation outline, demo script, truthful Q&A pack | — |
| `WORKLOG.md` | chronological work log, 2026-08-17 → 2026-10-01 *(package-local, gitignored)* | 2,404 lines |
| `context(1).md` | original project context, preserved verbatim *(package-local, gitignored)* | 1,568 lines |
| `pyproject.toml` | package metadata, dependencies, pytest config | — |
| `.gitignore` | ignore rules (incl. the two package-local files above) | — |

Source layout inside `src/evoagent/`:

| Subpackage | Files | Role |
|---|---|---|
| `agents/` | 7 | `AgentGenome` (6 genes), `Agent`/`AgentConfig`, prompt builders, `MockExecutor`, `LLMExecutor` |
| `benchmarks/` | 3 | task model + deterministic scoring contract, YAML loader with integrity checks |
| `evaluation/` | 9 | `Evaluator`, `FitnessCalculator`, `EvaluationResult`, vendored official IFEval checkers (`ifeval/`) |
| `evolution/` | 11 | `Population`/`PopulationFactory`, `TournamentSelector`, `GenomeMutator`, crossover, diversity, lineage, `EvolutionEngine`, results |
| `experiments/` | 27 | experiment configs/runners, guardrail builders, E0–E15 machinery, recovery/resume, robustness, ablation, stdlib statistics (`stats.py`) |
| `llm/` | 11 | `LLMSettings`, `LLMClient` ABC, OpenAI-compatible stdlib HTTP client, budget/cache/retry guardrails |
| `dashboard/` | 5 | read-only `ResultLoader`, `Registry`, schema normalizer, curated content, GET-only stdlib HTTP API serving `frontend/dist` |
| `repo/` | 9 | Phase 10 bounded diagnosis/patch/evaluation/workflow scaffolding (allowlisted; no arbitrary code execution) |

Top-level entry points (installed as modules): `python -m evoagent`, `python -m evoagent.smoke`, `python -m evoagent.real_llm`, `python -m evoagent.pilot`, `python -m evoagent.dashboard.api_server`.

---

## 3. Setup, test, run

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"                        # library + pytest (what the suite needs)
pytest -q --ignore=tests/repo/test_evaluation.py   # 1204 passed, 4 warnings
python -m evoagent                             # deterministic Review 1 run (MockExecutor, seed 42)
npm --prefix frontend run build               # dashboard UI -> frontend/dist (React + TypeScript)
python -m evoagent.dashboard.api_server        # read-only dashboard: API + UI (GET, localhost)
python scripts/analyze_research_results.py     # read-only analysis of research artifacts
pip install -e ".[dev,plot]"                   # optional: matplotlib for the chart script
python scripts/plot_review1_results.py         # -> results/fitness_progression.png
```

Real-LLM execution requires (1) explicit in-session authorization recorded in `docs/authorization.md`, (2) a loopback provider such as Ollama, (3) the guardrails of the chosen runner. Every driver ships with its authorization gate set to `False` and an empty in-session confirmation slot — asserted for every driver by `tests/experiments/test_driver_gates.py`. Cloud and paid providers are forbidden.

---

## 4. Evidence inventory

### Protected and immutable

- **24 md5-pinned artifacts** asserted unchanged by `tests/experiments/test_b3_batch.py::test_protected_artifacts_are_unchanged`: `benchmarks/review1_tasks.yaml`, `results/review1_result.json`, `results/diagnostic_result.json`, `results/research_result.json`, `results/phase12_opencode_pilot/result.json`, the E0 set, the E1 fresh set (result + 4 caches + recovery manifest), the E2 set, the E4 set (incl. `failure.json` + `resume.json`).
- **Protected output directories** (never written to by a later batch): `results/final/e0_calibration`, `e1_partial_2026-09-22`, `e1_research`, `e1_research_fresh`, `e2_static`, `e4_random_search`.
- **Full baseline:** all 125 files under `results/final/**` and `benchmarks/**` were checksummed before packaging and re-verified byte-identical afterwards (125/125 OK).
- **One documented post-baseline edit (2026-10-06):** `results/final/final_research/INTEGRITY_AUDIT.md` §1.2 received a dated erratum — the gate-reset table it printed had been wrong since 2026-09-30 (§8.1). No result, cache, checksum or authorization sheet changed; all 24 md5-pinned artifacts remain byte-identical.

### Key artifacts

| Path | What it is |
|---|---|
| `results/final/final_research/RQ_EVIDENCE_SYNTHESIS.md` | RQ-by-RQ evidence with numbers and paths |
| `results/final/final_research/INTEGRITY_AUDIT.md` | run/verification audit, gate state, 1,720-call accounting |
| `results/final/final_research/KEY_MEASURED_RESULTS.json` | machine-readable headline results |
| `results/final/final_research/EVIDENCE_INVENTORY.json` | artifact inventory |
| `results/final/final_research/LIMITATIONS_AND_UNAVAILABLE.md` | limitations and evidence that does not exist |
| `results/final/final_research/EXPERIMENT_STATUS_MATRIX.csv` | E0–E16 status matrix |
| `results/final/*/result.json` | 27 completed experiment results |
| `results/final/*/failure.json` | preserved honest failures (E4 attempt 1, E11 pop-6 attempt 1) |
| `results/review1_result.json` | frozen Review 1 deterministic result |
| `results/fitness_progression.png` | Review 1 fitness chart |
| `results/phase8_rq*.json` | mock-only Phase 8 infrastructure placeholders — **not research results** |

### Benchmarks

| File | Tasks | Status |
|---|---|---|
| `benchmarks/review1_tasks.yaml` | 5 | **FROZEN PROTECTED ARTIFACT** |
| `benchmarks/smoke_llm_tasks.yaml` | 2 | historical smoke set |
| `benchmarks/research_tasks.yaml` | 18 (T18, 6 categories) | research benchmark |
| `benchmarks/code_ai_tasks.yaml` | 10 (8 categories) | code/AI capability set, no code execution |

---

## 5. Research status at a glance

| Question | Status |
|---|---|
| RQ-1 — evolution vs. manual design | **Answered: not demonstrated** (baseline 0.6111 > evolved 0.5069) |
| RQ-S4 / EXP-D — diversity preservation | **UNANSWERED** — trigger never fired in 3 replications |
| RQ-S7 / EXP-F — fitness stability | Answered descriptively — R = 0.9358 (k = 3) |
| Efficiency / telemetry (E12) | Answered descriptively, 0 new calls |
| Gene importance (E14) / 10-generation (E15) | Answered descriptively, single seed |
| Cross-model (E16) | **PARTIALLY EXECUTED** (§24, 2026-10-06) — second model (`llama3.2:latest`) installed with user approval 2026-10-06; arm `qwen1_5b` COMPLETED 48/99 calls, arm `llama3_2` INCOMPLETE 54/99 calls (no `result.json`); gate closed again; §25 recovery prepared, not authorized, not executed, 0 calls |

Total provider calls: **1,720** for E0–E15 (measured from the 27 completed artifacts) **+ 102 for E16 = 1,822**. No statistical significance tests; no improvement over baseline claimed; results are descriptive and single-seed unless noted.

---

## 6. Known limitations and pre-existing issues

1. **Pre-existing test collection issue (intentionally not "fixed"):** `tests/repo/test_evaluation.py` cannot be collected because its module basename collides with `tests/evaluation/test_evaluation.py`. Run with `--ignore=tests/repo/test_evaluation.py` (1204 passed). The test is kept, not deleted.
2. **Single model, single seed:** one local model (`qwen2.5:1.5b`) on local Ollama; almost all arms are single-seed, so all conclusions are descriptive.
3. **RQ-S4 unanswered:** diversity preservation was implemented, tested, and executed three times but never triggered.
4. **Optional `[plot]` extra:** `scripts/plot_review1_results.py` needs matplotlib, which is not installed by default.
5. **`repo/context_extractor.py`** is Phase 10 Stage-1 scaffolding that is not wired into `workflow` and has no dedicated test — documented, not silently deleted.
6. **`results/phase8_rq*.json`** are mock-only infrastructure placeholders and must never be presented as research results.
7. **Type checking is not part of the project toolchain:** there is no mypy/pyright configuration in `pyproject.toml`; `mypy src/` reports pre-existing errors and is not a gate.
8. **No commits were made** — the working tree holds the documented modifications of §7 and §8 for the maintainer to review and commit.

---

## 7. What changed in the packaging pass

Working-tree changes only (nothing committed, no evidence touched):

| File | Change |
|---|---|
| `README.md` | rewritten for accuracy: 871 tests, E0–E15 completed, structure, reproducibility table, review order |
| `context.md` | statuses reconciled; §13 long-form history replaced by a summary + pointers (548 → 252 lines) |
| `docs/architecture.md` | fixed unclosed code fence, added `## Major Components`, experiment/evaluation architecture, safety & fail-closed design, A1–A14 empirical-exercise table |
| `docs/experiment.md` | added Research Questions + Final Status Summary + Methodological Limitations; corrected stale E8/§18, E2/E4, RQ2–RQ5 and estimated-vs-measured call figures; fixed heading levels |
| `docs/review1_evidence.md` | provenance note; stale counts/statuses reconciled (348 → 845 → 871; rows 14/15/16/20) |
| `docs/review1_demo.md` | provenance note; expected test count updated 348 → 845 → 871 |
| `pyproject.toml` | removed unused `numpy`; declared optional `plot` extra (matplotlib); trailing newline |
| `.gitignore` | added `.claude/` tool-state entry; trailing newline |
| `test_cache.json` | **deleted** — unreferenced stray cache file (backup at `/tmp/opencode/evoagent_cleanup/removed/`) |

Removed as non-evidence debris (no git history impact): `configs/` (empty), `.claude/` (empty), `src/evoagent.egg-info/` (build artifact), `__pycache__/`, `.pytest_cache/`.

**Unchanged on purpose:** `docs/authorization.md` (evidentiary), everything under `results/final/` and `benchmarks/`, all Python source and test code, `WORKLOG.md` (except formatting-only fixes: 5 unclosed code fences closed, 2 unfilled template blocks annotated, 2 never-run placeholders annotated).

---

## 8. What changed in the final quality pass (2026-10-01)

A single supported dashboard, accurate docs, real data only. No experiment, model pull,
authorization gate or commit was touched; `results/final/**`, `benchmarks/**` and every
protected artifact are byte-identical (§4).

| Area | Change |
|---|---|
| Dashboard backend | `api_server.py` rewritten: GET-only + `405 Allow: GET`, CORS for the local UI, `/api/*` routes (health, summary, experiments, experiment detail, research-questions, evidence, limitations, system) with legacy aliases, allowlisted discovery (a request id is matched against the discovered set, never joined onto a path), static hosting confined to `frontend/dist` with an extension allowlist and SPA fallback, `python -m evoagent.dashboard.api_server` entry point added |
| Dashboard data | new `schema.py` normalizes every documented `result.json` shape — a missing field stays `null` ("Not recorded"), never a guessed number; `content.py` holds the documented RQ/limitation text and reads every measured figure from an artifact at request time (27 artifacts, 1,720 calls, 6-row S4 trigger evidence, E14 ablation; as of the 2026-10-09 truth reconciliation: 29 artifacts — 28 `result.json` + 1 `failure.json` — and 1,822 calls) |
| Dashboard frontend | new `frontend/` React + TypeScript UI (Vite, Recharts): ConfigRouter landing, live demo (`#/demo`, posts to the separate demo server), overview, experiment table with filters, experiment detail, research questions, comparison, evidence, system — hash routing, no second data source, unit-tested helpers (28 vitest tests) |
| Removed | `src/evoagent/dashboard/static/` (hand-written HTML/CSS/JS) and `tests/dashboard/test_stage1..5.py`; `tests/dashboard/` now holds `test_api_server.py`, `test_registry.py`, `test_content.py` |
| Docs | README (dashboard section, structure, 871 tests), `context.md`, `docs/architecture.md` (Phase 11 rewritten), `docs/PACKAGE_MANIFEST.md` (this file), provenance notes in `docs/review1_demo.md` / `docs/review1_evidence.md` |
| `.gitignore` | dropped the stale `context.md` rule (the file is tracked); added `frontend/node_modules/`, `frontend/dist/`, `frontend/.vite/` |

**Unchanged on purpose:** everything under `results/final/` and `benchmarks/`, `docs/authorization.md`,
`docs/experiment.md` research content, all experiment code, and the `TEST_SUITE` block's documented
command (its `passed` count was re-verified: 871).

---

## 8.1 What changed in the driver-gate hardening pass (2026-10-06)

Closing the last open authorization gates and making the "every gate ships
closed" claim executable. No experiment, provider call or authorization sheet
was touched; `results/final/**` and `benchmarks/**` are unchanged except for the
dated §1.2 erratum in `INTEGRITY_AUDIT.md` (§4).

| Area | Change |
|---|---|
| Gates closed | `scripts/run_e1_recovery.py`, `scripts/run_e2_static.py` and both gates in `scripts/run_e4_random_search.py` — all set `False` again after their authorized 2026-09-27 executions |
| Gates added | `scripts/run_e0_calibration.py` (`E0_AUTHORIZATION_GRANTED`) and `scripts/run_e1_research.py` (`E1_FRESH_AUTHORIZATION_GRANTED`), which had shipped with no gate at all |
| Session slots | empty in-session confirmation slots plus strict equality checks on the E0, E1-fresh, E1-recovery, E2 and E4 drivers; `scripts/run_e8_followup.py`'s `E8_FOLLOWUP_USER_CONFIRMATION_RECEIVED` cleared (it was a byte-identical duplicate of `E8_FOLLOWUP_CONFIRMATION`, which its own preflight and comment forbade) |
| Overwrite guard | `scripts/run_e0_calibration.py` refuses to run when `result.json` already exists (exit 2) and under a test harness (exit 3), and only writes its config after the gate and confirmation pass |
| Enforcement | new `tests/experiments/test_driver_gates.py` (every `scripts/run_*.py` gate `False`, every confirmation slot empty or a pinned evidence receipt, every live driver declares a gate) and `tests/experiments/test_e0_calibration_driver.py` (6 driver-guard tests) |
| Claims | README §Reproducing the Supported Experiments, §3, §6 and `context.md` now point at the enforcing test; `INTEGRITY_AUDIT.md` §1.2 carries the erratum |
| Suite | 871 → **881 passed**, 4 warnings |

---

## 8.2 What changed in the E16 preparation pass (2026-10-06)

Cross-model experiment E16 prepared offline and stopped **before
authorization**: no gate opened, no confirmation string typed, no
provider call, no model pull, and no write under `results/` or
`benchmarks/**` (the 144-file preparation baseline re-verifies
byte-identical).

| Area | Change |
|---|---|
| Module | new `src/evoagent/experiments/e16_crossmodel.py` — two fresh arms (`qwen1_5b` = `qwen2.5:1.5b`, `llama3_2` = `llama3.2:latest`), only-model divergence check, budgets 99/78 per arm → **198/156 batch**, 13-entry metrics manifest, 7-item analysis plan, `PREPARED_UNPERFORMED` sheet, `run_e16_arm()` wrapper |
| Shared runner | `b3_batch.arm_experiment_config` / `control_fingerprint` / `run_b3_arm` gained an optional `model: str = MODEL` parameter (defaults preserve all historical behavior) plus a model-aware `comparison_note` |
| Driver | new `scripts/run_e16.py` — `E16_AUTHORIZATION_GRANTED = False`, empty confirmation slot, exits 1/2/3/4, sequential two-arm loop |
| Preflight | new `scripts/preflight_e16.py` — 18 checks, fully offline (no network import surface), **18 PASS / 0 FAIL** |
| Tests | new `tests/experiments/test_e16_preparation.py` (29 offline tests); `test_driver_gates.py::LIVE_DRIVER_GATES` now covers `run_e16.py` |
| Sheet | `docs/authorization.md` **§24** appended (§23 kept as the dated BLOCKED record with a superseded pointer); confirmation string 2597 chars, sha256 `8c6ecc3ef53a3367…`, **on file, never typed** |
| Status claims | BLOCKED → **PREPARED / NOT AUTHORIZED / NOT EXECUTED** in `docs/experiment.md`, `context.md`, `README.md`, `docs/architecture.md`, this manifest, `docs/review1_demo.md`, `docs/review1_evidence.md`, `src/evoagent/dashboard/content.py`, `frontend/src/pages/OverviewPage.tsx`; `results/final/**` left untouched (dated 2026-09-30 snapshots) |
| Suite | 881 → **910 passed**, 4 warnings (29 new E16 tests) |

---

## 8.3 What changed in the E16 execution + truth-reconciliation pass (2026-10-06 / 2026-10-09)

§8.2 above is the dated record of the *preparation* pass and is kept as
written. What followed, in order:

1. **Execution (2026-10-06, `docs/authorization.md` §24).** The §24
   confirmation string was typed in-session (`authorization.granted=true`,
   session `2026-10-06T12:51:00.688052+00:00`) and batch B6 ran
   sequentially: arm `qwen1_5b` **COMPLETED** (48/99 calls, best 0.8333,
   mean 0.7604, `result.json` at 12:53:18) and arm `llama3_2`
   **INCOMPLETE** (54/99 calls, 51 ok / 3 non-retryable `TimeoutError`,
   4/4 generations, no `result.json`, `failure.json` at 13:03:06, driver
   exit 4). Gate `E16_AUTHORIZATION_GRANTED` is `False` again and §24
   never resumes an incomplete batch.
2. **Recovery sheet (§25).** Prepared, **not** authorized, **not**
   executed, 0 provider calls; its confirmation string has never been
   typed.
3. **Truth reconciliation (2026-10-09, offline).** Every current-status
   document was rewritten from the artifacts: `README.md`,
   `context.md`, `docs/experiment.md`, `docs/architecture.md`,
   `docs/PACKAGE_MANIFEST.md` (this section), `docs/review1_demo.md`,
   `docs/review1_evidence.md`, `docs/authorization.md` (header + §23
   pointer only — §23/§24/§25 bodies untouched),
   `src/evoagent/experiments/e16_crossmodel.py` docstring,
   `scripts/run_e16.py` docstring + refusal text,
   `scripts/preflight_e16.py` check 17, and
   `tests/experiments/test_e16_preparation.py::test_docs_state_e16_reconciled`.
   Call accounting reconciled to **1,720 (E0–E15) + 102 (E16) = 1,822**;
   the dashboard now reports both scopes and 29 artifacts (28 completed
   + 1 incomplete). The dated 2026-09-30 snapshots under
   `results/final/final_research/` were **not** rewritten — they carry a
   dated correction notice instead.
   Source: `results/final/real_world_audit/remediation/01_e16_provenance_reconciliation.md`.

---

## 8.4 What changed in the benchmark case-study + CLI pass (2026-10-09 → 2026-10-11)

Engineering track (all offline-testable; suite 947 → 1062 → 1079 → 1081 → 1094 → 1168 → 1199 → 1202 → **1204**, verified 2026-10-23):

- **Benchmarks:** `scripts/ingest_ifeval.py` / `scripts/ingest_gsm8k.py` produced
  `benchmarks/ifeval_train.yaml` (400), `benchmarks/ifeval_test.yaml` (141, held-out),
  `benchmarks/gsm8k_150.yaml` (150). Official IFEval checkers vendored under
  `src/evoagent/evaluation/ifeval/` with a byte-identity fidelity test
  (834/834 constraints exercised; 832 byte-identical; deviations documented).
- **Scorers:** `ifeval` and `numeric_em` scoring modes in the evaluator (+46 tests).
- **Infrastructure:** `EvolutionEngine.max_workers` bounded ThreadPool evaluation
  (serial behavior byte-identical at 1), seed-keyed per-generation minibatch fitness,
  early-stop on flat generations, `EvolutionResult.stopped_early`, timeout-as-retryable,
  seed-in-cache-key, thread-safe budget/cache/counters, `PopulationFactory.initial_genomes`,
  `arm_experiment_config` benchmark/task/llm params, stdlib statistics module
  `src/evoagent/experiments/stats.py`.
- **Drivers:** `scripts/run_pilot.py`, `scripts/run_case_study.py` (authorization-gated),
  `scripts/run_all_case_study.sh`.
- **CLI:** `python -m evoagent` now exposes the planned `eval | analyze | demo | run`
  subcommands (all offline: mock executor or read-only artifact analysis; the bare
  invocation stays byte-identical to the historical demo run; the CLI opens no
  authorization gate — 17 new tests in `tests/test_cli.py`).
- **Docs:** `docs/PROJECT_PLAN.md` (closed 2026-10-11), `docs/CASE_STUDY_RESULTS.md`
  (honest case-study status), `PRESENTATION.md` (review pack), README/context/manifest/
  review docs reconciled to 1081 with the drift guard green.
- **Dashboard Case Study page (2026-10-12):** `GET /api/case-study` reads the pilot
  and case-study artifacts at request time (`build_case_study()` in
  `src/evoagent/dashboard/content.py`); `#/case-study` route in the SPA shows the
  pilot table, seed-42 trajectory, protocol, arm statuses, root causes, and all four
  pre-registered claims marked NOT TESTED. 13 new Python tests + 2 new frontend route
  tests; suite 1081 → 1094, drift guard re-synced.

- **ConfigRouter (2026-10-18):** per-prompt configuration routing on IFEval — new
  `src/evoagent/routing/{features,pool,classifier,router,report,demo_app}.py`, a
  gated driver `scripts/run_router_experiment.py` (gate closed), the seeded
  three-way split `results/router/split.json` (search 150 / dev 250 / test 141),
  `scripts/create_ifeval_split.py`, `GET /api/router`
  (`build_router()` in `src/evoagent/dashboard/content.py`), the `#/router`
  default-landing SPA page (`frontend/src/pages/RouterPage.tsx`), and
  `docs/ROUTER_PLAN.md` (pre-registered; `docs/authorization.md` §26). The page
  reported **PREPARED / NOT EXECUTED** until the gated experiment ran (2026-10-23). 74 new
  Python tests + 1 new frontend route test; suite 1094 → 1168, drift guard re-synced.

- **ConfigRouter evidence run (2026-10-23):** the reduced design (§26.4) executed
  on local Ollama `qwen2.5:1.5b` — 4 a-priori configurations scored on dev = first
  70 `search` tasks and all 141 `test` tasks (844 calls). Result: best-fixed
  **0.2908**, dynamic **0.2979** (difference **+0.0071**, 95% CI
  **[-0.0638, +0.0780]**, McNemar **p = 1.0000**, W/L/T 15/14/112) → verdict
  **INCONCLUSIVE** under the pre-registered rule; random **0.3617**, oracle
  **0.4894**. Artifacts: `results/router/{candidate_pool,router,router_report,router_meta}.json`;
  `docs/ROUTER_RESULTS.md` regenerated; `#/router` now reports EXECUTED. The Groq
  provider substitution (§26.5) was blocked by free-tier quotas (§26.6) and the
  evidence run reverted to local. No pre-registered claim is established.

- **Demo-track re-fit (2026-10-18):** `scripts/run_demo_refit.py` (gated demo
  track, `--check` = plan only) plus demo-app artifact preference
  (`router_demo.json` / `candidate_pool_demo.json`). Not evidence; writes only
  demo artifacts. 9 new Python tests; suite 1168 → 1199.

- **Demo-app provider fix (2026-10-23):** the demo now rebinds the portfolio
  genomes from the evidence model (`qwen2.5:1.5b`) to the demo provider model,
  and the demo cache key includes the model; free-text custom prompts are no
  longer scored (there is no reference answer). Verified with a live Groq
  `openai/gpt-oss-20b` call. 3 new tests; suite 1199 → 1202.
  `scripts/demo_review3.sh` starts the dashboard (8765) and demo (8770) together.

- **Dashboard live-demo page (2026-10-23):** `#/demo` in the SPA is a native
  React page that routes, runs and compares configurations by POSTing to the
  separate demo server (port 8770, CORS enabled there); the dashboard API
  itself stays GET-only and never issues a model call. 2 new Python tests
  (CORS preflight + headers) + 1 new frontend route test; suite 1202 → 1204,
  vitest 27 → 28.

Research track (1,330 new provider calls, then stopped): pilot COMPLETE (naive beats
CoT on both benchmarks); case study seed-42 evolve arm COMPLETE (evolution never
exceeded its naive seed); controls and seeds 43/44 partial; held-out evaluation never
run; **no pre-registered claim tested either way**. Root causes (search-space conformance
defect, 128-token truncation, minibatch noise) diagnosed and documented. Numbers:
`docs/CASE_STUDY_RESULTS.md`. Historical E0–E16 artifacts and the 24 protected files
untouched.

---

## 9. Verifying this package

```bash
# 1. Tests (1204 passed, 4 warnings)
pytest -q --ignore=tests/repo/test_evaluation.py

# 2. Protected artifacts still match their pinned md5s
pytest -q tests/experiments/test_b3_batch.py::test_protected_artifacts_are_unchanged

# 3. Docs still state the executed-experiment facts
pytest -q tests/experiments/test_e14_preparation.py tests/experiments/test_e15_preparation.py

# 4. Every driver gate ships closed (also part of step 1)
pytest -q tests/experiments/test_driver_gates.py

# 5. E16 is prepared but unauthorized and unexecuted (offline, 18 checks)
python scripts/preflight_e16.py
pytest -q tests/experiments/test_e16_preparation.py

# 6. Nothing unexpected in the tree
git status --short
```
