# Report 4 — Use Cases & Real Workflows (Phases 4 + 5)

**Scope:** for what real purpose could someone use EvoAgent today, and does it deliver on
that purpose end-to-end?
**Method:** three executed workflows (all offline, 0 provider calls) plus a use-case matrix
graded **DEMONSTRATED** / **PLAUSIBLE** / **NOT YET SUPPORTED**.

Evidence labels: **MEASURED** = executed in this audit; **OBSERVED** = read from an artifact;
**INFERRED** = reasoned; **POTENTIAL** = plausible but not exercised.

---

# Part A — Phase 5: three real workflows, executed

## Workflow 1 — "Rank candidate agent configurations from evidence I already have"

**Source:** `probes/workflow1_config_comparison.py` → `probes/workflow1_config_comparison.json`

| Field | Value |
|---|---|
| Input | `results/research_cache.json` (780 persisted outputs) + `benchmarks/research_tasks.yaml` |
| Process | offline cache-key re-derivation → shipped `Evaluator` + `FitnessCalculator` |
| Provider calls | **0** |
| Configurations fully covering T18 | **12** |

**Result (MEASURED):**

| # | Genome (planning, reasoning, verification, temp) | T18 fitness | T6 fitness |
|---|---|---|---|
| 1 | direct, concise, **none**, 0.55 | 1.000000 | 1.000 |
| 2 | direct, concise, **none**, 0.11 | 1.000000 | 1.000 |
| 3 | direct, structured, self_check, 0.08 | 0.944444 | 1.000 |
| … | (9 more) | … | … |
| 12 | (lowest) | **0.333** | **0.333** |

- Fitness spread across the 12 configurations: **0.333 → 1.000** (T18 and T6).
- **7 of 12 configurations score exactly 1.000 on T6.**
- Top two configurations are tied at 1.000 on T18 and differ only in temperature (0.55 vs 0.11).

**Verdict: WORKFLOW DELIVERS.** A user with existing evidence can rank configurations and
read off per-category weakness (the probe emits `per_category_mean` and `weakest_category`
per configuration) with zero LLM cost.

**Caveat (MEASURED, Report 3 §6):** the ranking has poor resolution at the top — 7/12 tie
on T6, and the top-2 tie on T18. The workflow works, but the *signal* it ranks on is
partly format noise (Report 2 §5: 12% of mean score).

---

## Workflow 2 — "Compare two arms of an existing experiment"

**Source:** `probes/workflow2_and_3.py` → `probes/workflow2_and_3.json`

Input: `results/final/e14_ablation/{control,freeze_verification}/result.json`

| Metric | control (all genes free) | freeze_verification | Δ |
|---|---|---|---|
| Status | COMPLETED | COMPLETED | — |
| Task set / seed | T6 / 42 | T6 / 42 | — |
| `fitness.best` | 0.833333 | 0.833333 | **0 (equal)** |
| `fitness.final_generation_mean` | 0.833333 | 0.583333 | **0.250** |
| `fitness.mean_over_generations` | 0.791667 | 0.635417 | 0.156 |
| best by generation | `[0.8333]×4` | `[0.8333]×4` | flat both |
| mean by generation | `[0.7917, 0.7917, 0.75, 0.8333]` | `[0.7083, 0.5833, 0.6667, 0.5833]` | — |
| diversity by generation | `[1.0, 1.0, 1.0, 0.5]` | `[0.75, 1.0, 0.5, 1.0]` | — |
| calls used / max | 54 / 99 | 48 / 99 | — |

**Human reading produced by the workflow (verbatim from the artifact):**
> "Both arms reached the same best fitness; only the population means differ.
> Single seed 42, descriptive only — no causal claim about the gene."

**Verdict: WORKFLOW DELIVERS, and it refuses to over-claim.** It surfaces the honest
conclusion — `best` is identical, only the means differ — instead of reporting the
0.25 gap as a discovery. That is exactly the right behaviour for a single-seed comparison.

**Note (OBSERVED):** the dashboard surfaces `best` prominently. On *this* pair of arms,
`best` says "no difference" while `final_generation_mean` says "0.25 difference". A reader
who only sees `best` gets the opposite impression from one who only sees the mean.
Reported as W-06 (Report 5 §4).

---

## Workflow 3 — "Load a completed experiment and explain where every number came from"

**Source:** `probes/workflow2_and_3.py` (second workflow block) → same JSON.

Input: `GET /api/experiments/e15_ten_gen` over `results/final/e15_ten_gen/result.json`

**Provenance chain (MEASURED):**

| Field | API value | Source field in artifact | Matches? |
|---|---|---|---|
| status | COMPLETED | `status` | ✅ |
| task set | T6 | `benchmark.task_ids` | ✅ |
| task ids | `instr_001, reas_001, struct_001, ver_001, plan_001, code_001` | artifact | ✅ |
| population / generations / seed | 4 / 10 / 42 | artifact | ✅ |
| best_fitness | 0.8333333333333334 | `fitness.best` | ✅ |
| final_generation_mean | 0.6666666666666667 | `fitness.final_generation_mean` | ✅ |
| calls_used / calls_max | 84 / 243 | `llm_execution.budget_used_calls` / `budget_max_calls` | ✅ |
| how_measured | "deterministic scoring contract per task (accepted/contains/json_keys)" | `evaluator.py` | ✅ |
| status note | "10 generations: best flat from generation 0; diversity declined; 0 immigrants." | `RQ_EVIDENCE_SYNTHESIS.md` §E15 | ✅ |

**Verdict: WORKFLOW DELIVERS.** Every dashboard number for E15 traces to a specific field
in a specific artifact. **3/3 provenance checks pass.**

---

# Part B — Phase 4: use-case matrix

Grading key:
- **DEMONSTRATED** — I executed it in this audit (or an artifact proves it ran).
- **PLAUSIBLE** — the code path exists and is coherent, but I did not / could not run it.
- **NOT YET SUPPORTED** — a documented prerequisite is unmet.

| # | Use case | Grade | Evidence |
|---|---|---|---|
| U1 | **Reproduce the headline deterministic experiment** from a clean checkout | **DEMONSTRATED** | Isolated run produced byte-identical `review1_result.json` (md5 `930630393618d801032eec055f37b13f`); historical file untouched |
| U2 | **Verify the implementation with the test suite** | **DEMONSTRATED** | 928 passed (documented command) / 931 passed (`--import-mode=importlib`) |
| U3 | **Browse and interrogate the research record** via the dashboard | **DEMONSTRATED** | 7/7 API endpoints 200; 7/7 routes render in headless Chromium; E15 provenance 3/3 (Workflow 3) |
| U4 | **Compare two experiment arms offline** | **DEMONSTRATED** | Workflow 2 — E14 control vs freeze_verification, with correct single-seed caveat |
| U5 | **Rank candidate configurations from persisted evidence** at zero LLM cost | **DEMONSTRATED** | Workflow 1 — 12 configurations, spread 0.333→1.000, per-category weakness reported |
| U6 | **Audit how a reported number was produced** (provenance chain) | **DEMONSTRATED** | Workflow 3 — 3/3 field-level matches; evaluator mode named explicitly |
| U7 | **Measure output quality independently of the scorer** | **DEMONSTRATED** | Report 3 — 355 outputs re-scored, 60 false negatives identified |
| U8 | **Run a new evolutionary experiment end-to-end with a real local model** | **PLAUSIBLE (gated by design)** | Pipeline is proven (E0–E16 exist; `python -m evoagent.smoke` covers wiring). Every driver ships `*_AUTHORIZATION_GRANTED = False` with an empty confirmation slot and refuses to run. README §Reproducing states this is intentional |
| U9 | **Evaluate one custom agent configuration** against T6/T18 without running evolution | **PLAUSIBLE** | `Evaluator.evaluate(task, execution_result)` + `FitnessCalculator` are directly callable; Workflow 1 is effectively this, executed on cached outputs |
| U10 | **Detect a fitness plateau / poor discriminating signal before trusting a run** | **PLAUSIBLE** | Detectable from per-task means (Report 3 §6), but no built-in diagnostic reports it |
| U11 | **Confirm cross-model generalization** | **NOT YET SUPPORTED** | E16 arm1 (`qwen2.5:1.5b`) COMPLETED 48/99 calls, best 0.8333; arm2 (`llama3.2`) **INCOMPLETE** 54/99 used, 3 non-retryable `TimeoutError`, no `result.json`. §25 recovery sheet prepared, never typed. `content.py:92` and `:285` correctly say "PARTIALLY EXECUTED" |
| U12 | **Claim diversity preservation improves search** | **NOT YET SUPPORTED** | The `diversity < 0.5` trigger never fired in 3 replications (seeds 42/43/44); 0 immigrants every time. RQ-S4 **UNANSWERED**, correctly labelled by the dashboard |
| U13 | **Re-run any historical experiment** | **NOT YET SUPPORTED** | By design: gates ship closed; ceilings never reset; cloud/paid forbidden; new sheet required per session |
| U14 | **Use EvoAgent as a production agent-configuration tuner** (CI/CD, repo-level tasks, tools) | **NOT YET SUPPORTED** | No tool layer exists (tool usage NOT EVALUABLE); no repository-level execution; no code execution sandbox; benchmark is 18 closed-form short answers; local Ollama only |
| U15 | **Trust the committed `frontend/dist` as the current UI** | **NOT YET SUPPORTED** | Bundle built 14:25 is older than `OverviewPage.tsx` edited 18:17; still prints pre-E16 text |
| U16 | **Trust `/api/summary` as a self-consistent statement of project status** | **NOT YET SUPPORTED** | `distinct_experiments` contains E16 while `blocked_experiments` = `["E16"]` and `limitations_headline` says E16 has "0 calls" — in one payload. Report 5 |

---

## Summary of Part B

**DEMONSTRATED: 7** (U1–U7) — all offline, all reproducible, all evidence-backed.
**PLAUSIBLE: 3** (U8–U10) — code paths exist and are coherent; U8/U9 gated by an
intentional, documented authorization design rather than by broken code.
**NOT YET SUPPORTED: 6** (U11–U16).

**INFERRED:** the seven demonstrated use cases all share one property — they are
**read/analysis/reproduce** operations over evidence that already exists. The two use
cases a buyer or research consumer would care most about — *tune a new configuration with
a real model* (U8) and *generalize beyond one model* (U11) — are respectively gated by
design and empirically incomplete.

---

## Part C — is the "authorization gate" a defect or a feature?

This needs stating precisely, because it shapes every conclusion.

**OBSERVED:** `README.md` §Reproducing the Supported Experiments says the drivers
"refuse to run until the exact sheet string is typed again in the executing session
(asserted for every driver by `tests/experiments/test_driver_gates.py`)". Every batch in
`docs/authorization.md` records an exact in-session confirmation string, a ceiling, and a
spend. E16's §24 string is marked **"ON FILE — SPENT 2026-10-06"**; its §25 recovery
string is **"ON FILE — NEVER BEEN TYPED"**.

**INFERRED:** this is a *deliberate* control for a 3-member academic project running a
local model — it prevents silent re-spending and makes each execution auditable. It is
the most disciplined thing in the repository.

**But for the use-case question it is a hard boundary:** EvoAgent as shipped is a
**reproducible evidence package**, not an on-demand optimization service. A new user can
*read, verify, compare, rank and reproduce* — they cannot *run* without a human
authorizing each batch. That is a legitimate scope; it just must not be confused with
"runnable tool".

---

# Part D — Phase 5 conclusion

| Workflow | Delivered? | Calls | Key output |
|---|---|---|---|
| 1 — Rank configurations offline | **Yes** | 0 | 12 configs, spread 0.333→1.000, 7/12 tie at 1.000 on T6 |
| 2 — Compare two arms | **Yes** | 0 | Δfinal-mean 0.25, Δbest 0.0, correct single-seed caveat |
| 3 — Explain a number's provenance | **Yes** | 0 | 3/3 field matches for E15 |

**All three required workflows execute offline, end-to-end, with 0 provider calls, and
produce honest output.** Workflow 2's refusal to convert a single-seed delta into a claim
is a genuine quality signal for the codebase.

**The limiting factor is not the tooling — it is the metric it operates on.**
Workflow 1 ranks configurations using a fitness that is 12% format noise and saturates for
7/12 candidates (Reports 2–3). The plumbing is sound; the ruler is soft.

---
*Evidence: `probes/workflow1_config_comparison.{py,json}`, `probes/workflow2_and_3.{py,json}`,
`probes/phase1_components.json`, E14/E15/E16 artifacts (read-only).
Phases 4 + 5 status: COMPLETE.*
