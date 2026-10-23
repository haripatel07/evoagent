# ConfigRouter — Results

**Project:** EvoAgent (B.Tech AIML Minor Project, AIML401, AY 2026–27)
**Feature:** ConfigRouter — configuration-portfolio selection with learned per-prompt routing
**Domain:** Instruction-Following Agent on IFEval
**Pre-registration:** `docs/ROUTER_PLAN.md` (frozen before any run)
**Authorization:** `docs/authorization.md` §26
**Status:** **EXECUTED** — report generated 2026-10-23
**Verdict (predeclared rule):** **INCONCLUSIVE**
**Design:** reduced (§26.4) — 4-config portfolio frozen a priori

> Every figure below is read from `results/router/router_report.json`. See §8
> for how to reproduce.

---

## 1. Artifacts

| Item | Artifact |
|---|---|
| Seeded 3-way split | `results/router/split.json` (search 150 / dev 250 / test 141, seed 42, hash `8ac1735141f0206d`) |
| Candidate portfolio (4 configs, a priori) | `results/router/candidate_pool.json` |
| Router (depth-3 tree) | `results/router/router.json` |
| Held-out evaluation | `results/router/router_report.json` |
| Evidence page | `#/router` (`frontend/src/pages/RouterPage.tsx`) |

The split is an **internal holdout**: the 541 tasks are the full official IFEval
evaluation set; no official IFEval train split exists locally.

## 2. Pre-registered claim

> On the held-out IFEval test partition, a router that selects one of **4 agent
> configurations per instruction** achieves higher constraint-satisfaction
> accuracy than the **best single configuration selected on the development
> partition**.

- **H0:** dynamic router accuracy ≤ dev-selected fixed accuracy.
- **H1:** dynamic router accuracy > dev-selected fixed accuracy.

## 3. Protocol

- 4-config portfolio **frozen a priori by design diversity** (no search sweep); development = the first 70 tasks of the `search` partition (`--dev-limit 70`); the 141-task `test` partition was untouched.
- Temperature 0.3; max tokens 512; local Ollama `qwen2.5:1.5b`.
- Router: pure-Python decision tree, depth 3, min samples/leaf 12; features from instruction text only.
- All 141 test tasks scored for every finalist; best-fixed, dynamic, uniform-random and oracle derived from the same matrix.
- 95% paired bootstrap CI (10,000 replicates), exact McNemar, win/loss/tie.
- Baseline chosen on **dev only**; the test set is measurement only.

## 4. Decision rule (predeclared)

| Outcome | Criterion |
|---|---|
| **Positive** | dynamic > fixed; 95% paired bootstrap CI lower bound > 0 |
| **Inconclusive** | point estimate positive but CI includes 0 |
| **Negative** | dynamic ≤ fixed, or CI upper bound ≤ 0 |

## 5. Results (test n = 141)

| System | Accuracy |
|---|---|
| **Best-fixed (dev-selected)** — `template_v4_minimal__direct__structured__none` | 0.2908 |
| **Dynamic (router)** | 0.2979 |
| Uniform-random | 0.3617 |
| Oracle (non-deployable) | 0.4894 |

- **Finalists:** `template_v1_basic__direct__concise__none`, `template_v2_structured__plan_first__structured__self_check`, `template_v3_selfcheck__plan_first__concise__self_check`, `template_v4_minimal__direct__structured__none`
- **Difference (dynamic − fixed):** +0.0071
- **95% paired bootstrap CI:** [-0.0638, +0.0780]
- **Exact McNemar p:** 1.0000
- **Win / loss / tie (dynamic vs fixed):** 15 / 14 / 112

**Verdict: INCONCLUSIVE.** The point estimate favours dynamic routing but the 95% paired bootstrap CI includes zero, so the effect is **inconclusive** under the predeclared rule.
- **Descriptive only (no post-hoc claim):** uniform-random 0.3617 exceeded both point estimates, and the oracle bound is 0.4894; both come from the same matrix and are reported as-is.

## 6. Cost

- Total scored calls on test: 564
- The run is cache-backed; per-call and per-config counts are in the report JSON.

## 7. Live demo (separate from evidence)

A demo-only track runs the same router against **Groq `openai/gpt-oss-20b`**
(`src/evoagent/routing/demo_app.py`, port 8770). It is explicitly separate from
the evidence track; cached responses are labelled **CACHED REPLAY**. The demo is
not evidence and no claim rests on it.

## 8. Honesty guardrails

1. Claim frozen before any run (`docs/ROUTER_PLAN.md`).
2. Baseline chosen on dev only; test set used for measurement only.
3. No router adjustment after test evaluation.
4. Null / inconclusive results reported as null / inconclusive.
5. Gate ships closed; execution required the exact §26 string plus the env gate.
6. Every figure above is read from `results/router/router_report.json`.
7. **Reduced design (§26.4, deadline-driven):** the 32-candidate search sweep was replaced by a 4-config portfolio frozen a priori, and development was trimmed to 70 tasks; dev selection is therefore noisier than the original plan.
