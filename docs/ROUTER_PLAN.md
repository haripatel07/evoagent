# EvoAgent ConfigRouter — Pre-registered Experiment Plan

**Project:** EvoAgent (B.Tech AIML Minor Project, AIML401, AY 2026–27)
**Feature:** ConfigRouter — Configuration-Portfolio Selection with Learned Per-Prompt Routing
**Domain:** Instruction-Following Agent on IFEval
**Date:** 2026-10-18
**Status:** PRE-REGISTERED (frozen before any experiment run)

---

## 1. Claim (Pre-registered)

> On the held-out IFEval test partition, a router that selects one of **4 agent configurations per instruction** achieves higher **constraint-satisfaction accuracy** than the **best single configuration selected on the development partition** — with model, prompts, decoding, token budget, scoring and test set all frozen in advance.

**Formal null hypothesis (H0):** The dynamic router's held-out accuracy ≤ the development-selected fixed configuration's held-out accuracy.

**Alternative (H1):** The dynamic router's held-out accuracy > the fixed baseline's held-out accuracy.

**Decision rule:**
- **Positive:** Dynamic accuracy > fixed accuracy; 95% paired bootstrap CI lower bound > 0.
- **Inconclusive:** Point estimate positive but 95% CI includes 0.
- **Negative:** Dynamic accuracy ≤ fixed accuracy, or CI upper bound ≤ 0.

All three outcomes are acceptable and will be reported honestly.

---

## 2. Data Protocol (Frozen)

### Source
- **Benchmark:** IFEval (official evaluation set, 541 tasks). Local file: `data/raw/ifeval.jsonl` (541 rows).
- **YAML benchmarks:** `benchmarks/ifeval_train.yaml` (400), `benchmarks/ifeval_test.yaml` (141) — loaded via existing loader.
- **No official IFEval train split exists** locally. The 541 tasks constitute the full official evaluation set.

### Three-way Disjoint Split (Seeded, Persisted)
| Partition | Size | Purpose | Persisted to |
|---|---|---|---|
| `search` | 150 | Bounded candidate configuration search (evolution) | `results/router/split.json` |
| `dev` | 250 | Outcome matrix, router training, **best-fixed baseline selection** | `results/router/split.json` |
| `test` | 141 | **One frozen evaluation**; measurement only | `results/router/split.json` |

- **Split algorithm:** Deterministic shuffle with fixed seed (42), then slice. Question IDs and original IFEval keys persisted.
- **Label:** "Internal holdout" — honestly acknowledged in all reports. No official IFEval train split exists locally.
- **Leakage guard:** Router features use **instruction text only** (the IFEval prompt); constraint metadata (family, count, kwargs) is derived from the instruction at inference time, which is legitimate — the instruction *is* the user request.

### Split Manifest (`results/router/split.json`)
```json
{
  "seed": 42,
  "total_tasks": 541,
  "source": "data/raw/ifeval.jsonl",
  "label": "internal_holdout",
  "partitions": {
    "search": {"ids": [...], "n": 150},
    "dev": {"ids": [...], "n": 250},
    "test": {"ids": [...], "n": 141}
  },
  "created_at": "2026-10-18T...",
  "hash": "sha256-of-ids..."
}
```

---

## 3. Configurations (Bounded, Not a Big Evolution Sweep)

### Search Space
- **4 versioned, hand-authored prompt templates** (not free-form mutation):
  - `template_v1_basic`: "You are a helpful assistant. Follow the user's instructions precisely."
  - `template_v2_structured`: "You are a precise instruction-following assistant. Produce output that satisfies every constraint."
  - `template_v3_selfcheck`: "You are a careful instruction-following assistant. Plan your response, then verify each constraint before finalizing."
  - `template_v4_minimal`: "Follow the instruction. Output only the required result."
- **Strategy combinations (2×2×2 = 8):**
  - `planning_strategy` ∈ {`direct`, `plan_first`}
  - `reasoning_strategy` ∈ {`concise`, `structured`}
  - `verification_strategy` ∈ {`none`, `self_check`}
- **Temperature:** fixed at **0.3** initially (holds variance down).
- **Max tokens:** **512** (wired through `AgentConfig.from_genome` and `LLMExecutor` — fixes root cause #2).
- **Total candidate configs:** 4 templates × 8 strategy combos = **32** (fixed enumeration, not mutation-driven).

### Selection Process
1. **Search phase:** Evaluate all 32 configs on `search` (150 tasks).
2. **Rank** by dev accuracy on `dev` (250 tasks) for the top ~12 candidates.
3. **Select top-4** by **accuracy + behavioral complementarity** (pairwise per-question correctness disagreement ≥ 0.15), not gene diversity.
4. If 4 useful configs don't exist → report limitation and use fewer (minimum 2).

---

## 4. Router (Pure Python, No New Dependencies)

### Model
- **Shallow decision tree** (max depth = 3, min leaf ≈ 12 training examples).
- Implemented in pure Python (`src/evoagent/routing/classifier.py`) — no `sklearn` required.

### Features (Deterministic, From Instruction Text Only)
| Group | Features |
|---|---|
| Size | word_count, char_count, sentence_count |
| Numeric | numeric_token_count, distinct_operand_count |
| Operators | plus_count, minus_count, multiply_count, divide_count, percent_count, dollar_count, fraction_count |
| Language cues | remaining_count, each_count, total_count, per_count, more_count, less_count, twice_count, half_count, how_many_count, how_much_count |
| IFEval-specific | constraint_family_count (per 9 families), total_constraints, has_keywords, has_format, has_length, has_case, has_startend, has_punctuation |

All features computed from `BenchmarkTask.input` (the IFEval instruction). **No `expected_output` used.**

### Labeling (Per Dev Task)
- **Unique winner** → that config ID.
- **Tie for best** → **global-best fallback config** (chosen on dev accuracy), not arbitrary tie-break.
- **Tie prevalence** reported; if > 30% of dev tasks tie, the experiment notes limited routing headroom.

### Fallback
- If router reaches a leaf with no clear winner or unseen feature combination → route to global-best config.

### Output
`router.json` includes: tree structure, feature names, feature normalization params, training split hash, fallback config ID, tie rate, leaf class shares.

---

## 5. Evaluation (Matrix = Single Source of Truth)

### Design
- Evaluate all **4 final configurations** on **all 141 test tasks** = **564 model calls** (4 × 141).
- Persist for each (task, config): question ID, config hash, raw output, parsed answer, constraint-satisfaction score, latency, error status, model/decoding version.
- Cache keys include model, config, prompt, decoding params — no stale reuse.

### Derived Systems (All from the SAME Matrix)
| System | Selection Method |
|---|---|
| **Best-fixed (manual)** | Highest development accuracy among the 4 configs |
| **Dynamic (router)** | Router-chosen config per test task |
| **Uniform random** | Uniform over 4 configs, averaged |
| **Oracle** | Per-task max (non-deployable upper bound) |

### Primary Metric
**Constraint-satisfaction accuracy** (fraction of constraints satisfied per task, averaged across test tasks).

### Statistical Tests
1. **Paired bootstrap CI (95%):** 10,000 replicates; resampling unit = test question ID. Difference = dynamic − fixed.
2. **Exact McNemar test:** Paired binary outcomes (correct/incorrect per task).
3. **Win/loss/tie counts:** Raw counts for transparency.

### Oracle Reporting
Oracle clearly labeled: "Non-deployable upper bound — uses per-task knowledge of all 4 configs' outcomes."

---

## 6. Root-Cause Fixes (From Prior Case Study)

| Root Cause | Fix |
|---|---|
| Search-space conformance (system_prompt frozen) | **Versioned prompt templates** (4 hand-authored, not free-form mutation) |
| 128-token cap truncates length tasks | **512 tokens wired** through `AgentConfig.from_genome` → `LLMExecutor` |
| Minibatch noise (n=12) | **Stable search subset** — every candidate evaluated on the same 150 tasks; no moving minibatches |

---

## 7. Live Demo (Separate from Evidence)

### Systems
- **Evidence track:** Local Ollama `qwen2.5:1.5b` (as above).
- **Demo track:** Groq `openai/gpt-oss-20b` (current free-tier model; `llama-3.1-8b-instant` deprecated 2026-08-16).
- **Small Groq re-fit** (~240–400 calls on `dev` subset) → `router_demo.json` so demo router matches demo model.

### Demo Modes
| Mode | Input | Output | Correctness |
|---|---|---|---|
| **Benchmark** | Select known IFEval task | Routing decision + feature vector + tree path + fixed vs dynamic outputs + constraint scores + verdict | Yes (reference answer exists) |
| **Custom** | Type any instruction | Routing decision + feature vector + tree path + fixed vs dynamic outputs + latency | **No verdict** (no reference answer) |

### Reliability
- Groq credentials: env only (`GROQ_API_KEY`, `EVOAGENT_DEMO_BASE_URL=https://api.groq.com/openai/v1`, `EVOAGENT_DEMO_MODEL=openai/gpt-oss-20b`).
- **Cached fallbacks** labeled **CACHED REPLAY** for all rehearsed scenarios.
- Pre-warm model on startup; per-call timeout + spinner.
- 3 rehearsed hero scenarios: dynamic wins / tie / fixed wins.

### Cost Framing
- Normal routed inference: **1 call/instruction** (router selects config, then one generation).
- Side-by-side demo: **2 calls** (one per comparison arm) — for visibility only.

---

## 8. Surfaces (Reuse Existing, Minimal New Code)

### New Code
```
src/evoagent/routing/
  __init__.py
  features.py      # prompt feature extraction (input-only)
  pool.py          # candidate pool + top-k selection
  classifier.py    # pure-Python decision tree
  router.py        # Router: features -> config + fallback
  report.py        # metrics, bootstrap CI, McNemar, comparison table
  demo_app.py      # stdlib HTTP server (port 8770) + interactive page
benchmarks/ifeval_router.yaml   # 541 tasks with router-ready features (optional)
scripts/
  run_router_experiment.py  # gated: pool|train|eval|report
  run_demo_refit.py         # small Groq re-fit
results/router/
  split.json
  candidate_pool.json
  router.json
  router_report.json
  router_demo.json
  demo_cache.json
docs/
  ROUTER_PLAN.md          # THIS DOCUMENT (pre-registration)
  ROUTER_RESULTS.md       # final results
  REVIEW3_PRESENTATION.md # ConfigRouter-only deck
frontend/src/pages/RouterPage.tsx  # evidence page (default landing)
tests/
  routing/
  experiments/test_router_driver.py
  dashboard/test_router_content.py
```

### Reused (No Changes)
- `LLMExecutor`, `OpenAICompatibleClient`, budget/cache/retry chain, `Evaluator` (`ifeval` mode), benchmark loader, dashboard API/SPA, test infrastructure.

---

## 9. Call Budget (Local Ollama)

| Stage | Configs × Tasks | Calls |
|---|---|---|
| Search (10 candidates × 150) | 1,500 | ~1,500 |
| Dev eval (4 finalists × 250) | 1,000 | ~1,000 |
| Test eval (4 × 141) | 564 | ~564 |
| **Total local** | | **~3,064** |
| Groq demo re-fit (optional) | 4 × 60–100 | 240–400 |

- **Cached/resumable** — budget-guarded, seeded, deterministic.
- Estimated wall-clock: 4–7 h overnight on local Ollama.

---

## 10. Success Criteria (Predeclared)

| Outcome | Criterion |
|---|---|
| **Positive** | Dynamic accuracy > fixed; 95% paired bootstrap CI lower bound > 0 |
| **Inconclusive** | Point estimate positive but CI includes 0 |
| **Negative** | Dynamic ≤ fixed, or CI upper bound ≤ 0 |

All three are acceptable final results. No post-hoc adjustments after seeing test results.

---

## 11. Guardrails (Non-negotiable)

1. Claim frozen in this document before any run.
2. Baseline chosen on **dev only**; test set used for measurement only.
3. No test-set tuning or router adjustments after test evaluation.
4. Null/inconclusive results reported as null/inconclusive.
5. Gate closed until authorized (`scripts/run_router_experiment.py` with exact confirmation string).
4. Groq key via env only, never committed.
5. Demo cached fallbacks explicitly labeled **CACHED REPLAY**.
6. All artifacts traceable: question IDs, config hashes, seeds, timestamps.

---

## 12. Timeline

| Day | Phase |
|---|---|
| **Day 1 AM** | Freeze spec: split manifest, parser edge-case tests, config IDs, seeds, 512-token wiring. **No expensive run until stable.** |
| **Day 1** | Search 10 candidates → freeze 4 (accuracy + complementarity). |
| **Day 1 PM** | Dev matrix → train router + select best-fixed; leakage/tie/fallback tests. |
| **Day 2** | Locked test run → report (bootstrap CI, McNemar, win/loss/tie, oracle, cost). |
| **Day 2–3** | Demo server + rehearsal (with cached fallback) → `#/router` default landing → ConfigRouter-only deck → full regression suite. |

---

## 13. Deliverables Checklist

- [ ] `docs/ROUTER_PLAN.md` (this doc — pre-registration)
- [ ] `results/router/split.json` (seeded, question IDs, hash)
- [ ] `results/router/candidate_pool.json` (32 configs, search/dev scores, complementarity scores, top-4 selection rationale)
- [ ] `results/router/router.json` (tree, features, fallback, tie rate, split hash)
- [ ] `results/router/router_report.json` (test matrix, bootstrap CI, McNemar, win/loss/tie, oracle, cost)
- [ ] `results/router/router_demo.json` (Groq re-fit router, if used)
- [ ] `results/router/demo_cache.json` (rehearsed scenario fallbacks)
- [ ] `src/evoagent/routing/{features,pool,classifier,router,report,demo_app}.py`
- [ ] `scripts/run_router_experiment.py` (gated driver)
- [ ] `scripts/run_demo_refit.py` (if Groq re-fit used)
- [ ] `frontend/src/pages/RouterPage.tsx` (evidence page, default landing)
- [ ] `docs/ROUTER_RESULTS.md` (final honest results)
- [ ] `docs/REVIEW3_PRESENTATION.md` (ConfigRouter-only deck)
- [ ] Tests: `tests/routing/*`, `tests/experiments/test_router_driver.py`, `tests/dashboard/test_router_content.py`
- [ ] Full regression suite green; drift-guard docs synced (`TEST_SUITE` + 5 docs)

---

## 14. Sign-off

**Pre-registered by:** _________________________ **Date:** 2026-10-18

**Approved for execution:** _________________________ **Date:** ___________

*This plan is frozen. Any deviation must be documented with rationale and timestamped before the next run.*