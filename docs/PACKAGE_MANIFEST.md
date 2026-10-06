# EvoAgent — Package Manifest

Final inventory of the submitted package: what is in it, what it does, how to run it, what is evidence, and what is deliberately absent.

- **Project:** EvoAgent — Evolutionary Framework for Autonomous Generation and Optimization of AI Agents (B.Tech AIML Minor Project, AIML401, AY 2026–27, team of 3)
- **Package state:** finalized 2026-10-01 after the full test sweep (871 passed) and evidence integrity check (125/125 protected files byte-identical); re-verified 2026-10-06 after the driver-gate hardening pass (881 passed, 24/24 md5-pinned artifacts byte-identical, see §8.1)
- **Git state:** branch `main`; the working tree holds the documented modifications of the packaging pass and the final quality pass (§7, §8) — nothing was committed by either pass
- **Research status:** E0–E15 **COMPLETED** (27 result artifacts, 1,720 provider calls); E16 **BLOCKED**; RQ-1 answered *not demonstrated*; RQ-S4 **unanswered**

---

## 1. Where to start

Read in this order:

1. [`README.md`](../README.md) — orientation, setup, commands, structure, research status.
2. `results/final/final_research/RQ_EVIDENCE_SYNTHESIS.md` — the research questions and their evidence.
3. `results/final/final_research/INTEGRITY_AUDIT.md` — what was run, what was changed, what was verified.
4. [`docs/experiment.md`](experiment.md) — methodology, E0–E16 matrix, validity rules, methodological limitations.
5. [`docs/architecture.md`](architecture.md) — how the code is put together.
6. [`docs/authorization.md`](authorization.md) — the authorization protocol and every confirmation record (evidentiary; do not edit).

---

## 2. Directory map

| Path | Contents | Count |
|---|---|---|
| `src/evoagent/` | library code (8 subpackages) | 79 files / 20,494 LOC |
| `frontend/` | read-only dashboard UI (React + TypeScript, Vite) | 27 files (21 source) |
| `tests/` | test suite (unit + experiment-documentation tests) | 58 files / 18,600 LOC |
| `scripts/` | authorized experiment drivers, preflights, audit and analysis tools | 25 files / 9,618 LOC |
| `docs/` | documentation (this file included) | 6 files |
| `benchmarks/` | task sets (Review 1 frozen, smoke, research T18, code/AI T10) | 4 YAML files |
| `results/` | all experiment artifacts and historical results | 140 files (121 under `results/final/`) |
| `README.md` | orientation and quick start | 339 lines |
| `context.md` | current-state maintainer context (architecture, status, rules) | 253 lines |
| `WORKLOG.md` | chronological work log, 2026-08-17 → 2026-10-01 *(package-local, gitignored)* | 2,404 lines |
| `context(1).md` | original project context, preserved verbatim *(package-local, gitignored)* | 1,568 lines |
| `pyproject.toml` | package metadata, dependencies, pytest config | — |
| `.gitignore` | ignore rules (incl. the two package-local files above) | — |

Source layout inside `src/evoagent/`:

| Subpackage | Files | Role |
|---|---|---|
| `agents/` | 7 | `AgentGenome` (6 genes), `Agent`/`AgentConfig`, prompt builders, `MockExecutor`, `LLMExecutor` |
| `benchmarks/` | 3 | task model + deterministic scoring contract, YAML loader with integrity checks |
| `evaluation/` | 4 | `Evaluator`, `FitnessCalculator`, `EvaluationResult` |
| `evolution/` | 11 | `Population`/`PopulationFactory`, `TournamentSelector`, `GenomeMutator`, crossover, diversity, lineage, `EvolutionEngine`, results |
| `experiments/` | 24 | experiment configs/runners, guardrail builders, E0–E15 machinery, recovery/resume, robustness, ablation |
| `llm/` | 11 | `LLMSettings`, `LLMClient` ABC, OpenAI-compatible stdlib HTTP client, budget/cache/retry guardrails |
| `dashboard/` | 5 | read-only `ResultLoader`, `Registry`, schema normalizer, curated content, GET-only stdlib HTTP API serving `frontend/dist` |
| `repo/` | 9 | Phase 10 bounded diagnosis/patch/evaluation/workflow scaffolding (allowlisted; no arbitrary code execution) |

Top-level entry points (installed as modules): `python -m evoagent`, `python -m evoagent.smoke`, `python -m evoagent.real_llm`, `python -m evoagent.pilot`, `python -m evoagent.dashboard.api_server`.

---

## 3. Setup, test, run

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"                        # library + pytest (what the suite needs)
pytest -q --ignore=tests/repo/test_evaluation.py   # 881 passed, 4 warnings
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
| Cross-model (E16) | **BLOCKED** — second model not installed |

Total provider calls (E0–E15): **1,720** (measured from the 27 completed artifacts). No statistical significance tests; no improvement over baseline claimed; results are descriptive and single-seed unless noted.

---

## 6. Known limitations and pre-existing issues

1. **Pre-existing test collection issue (intentionally not "fixed"):** `tests/repo/test_evaluation.py` cannot be collected because its module basename collides with `tests/evaluation/test_evaluation.py`. Run with `--ignore=tests/repo/test_evaluation.py` (881 passed). The test is kept, not deleted.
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
| Dashboard data | new `schema.py` normalizes every documented `result.json` shape — a missing field stays `null` ("Not recorded"), never a guessed number; `content.py` holds the documented RQ/limitation text and reads every measured figure from an artifact at request time (27 artifacts, 1,720 calls, 6-row S4 trigger evidence, E14 ablation) |
| Dashboard frontend | new `frontend/` React + TypeScript UI (Vite, Recharts): overview, experiment table with filters, experiment detail, research questions, comparison, evidence, system — hash routing, no second data source, unit-tested helpers (23 vitest tests) |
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

## 9. Verifying this package

```bash
# 1. Tests (881 passed, 4 warnings)
pytest -q --ignore=tests/repo/test_evaluation.py

# 2. Protected artifacts still match their pinned md5s
pytest -q tests/experiments/test_b3_batch.py::test_protected_artifacts_are_unchanged

# 3. Docs still state the executed-experiment facts
pytest -q tests/experiments/test_e14_preparation.py tests/experiments/test_e15_preparation.py

# 4. Every driver gate ships closed (also part of step 1)
pytest -q tests/experiments/test_driver_gates.py

# 5. Nothing unexpected in the tree
git status --short
```
