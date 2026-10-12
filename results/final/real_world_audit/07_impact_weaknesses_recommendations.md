# Report 7 — Impact, Weak Points & Recommendations (Phases 8 + 9 + 10)

**Scope:** (8) does EvoAgent's output matter outside this repository? (9) adversarial
weak points; (10) what to fix, in what order.
**Call budget:** 0 provider calls.

Evidence labels: **MEASURED**, **OBSERVED**, **DERIVED**, **INFERRED**, **POTENTIAL**.

---

# PART A — Phase 8: Impact

## A1. The honest impact question

EvoAgent's stated purpose (README §Problem Statement) is to *automatically discover
LLM-agent configurations that perform better, more robustly, or more efficiently than
static and manually configured agents.*

So the impact question is not "is the code good" — it is: **did the system produce a
configuration anyone should adopt, and would adopting it change an outcome?**

### The measured answer

**MEASURED across 16 completed experiments, 1,720 provider calls (E0–E15):**

| Comparison | Baseline | Best evolved | Delta | Direction |
|---|---|---|---|---|
| E1 evolution vs manual design (3 seeds) | 0.6111 | 0.5069 (population mean) | **−0.1042** | **worse** |
| E1 initial population | 0.5556 | 0.5069 evolved | −0.0487 | **worse** |
| E4 random search (K=12) vs manual baseline | 0.6111 | 0.6111 | **0.0000** | tie |
| E5–E11 ablation arms vs manual baseline | 0.6111 | 0.8333 (E5-arm_a/b) | **+0.2222** | better |
| E14 gene ablation, all 5 arms | — | best 0.8333 everywhere | — | no separation on `best` |
| E15 10-generation horizon | 0.8333 at gen 0 | 0.8333 at gen 9 | **0.0000** | **flat** |

**INFERRED:** the project's own primary research question has a **negative** answer, and
the project says so in four places. That is the correct scientific outcome and it is
reported honestly.

But read the ablation rows again: **E5–E11 arms reach 0.8333 while the manual baseline
is 0.6111.** That looks like a +0.22 improvement — yet the project does *not* claim it,
because:

- E1 ran on **T18**; E5–E11 ran on **T6**. `docs/experiment.md` validity rule 5 forbids
  mixing task sets within a comparison. **MEASURED:** the fitness numbers are simply not
  on the same scale.
- E5–E11 are single-seed (42). No significance test was run.

**This is the single most important thing a reader must understand about EvoAgent's
results: the number that looks like a win (0.8333 vs 0.6111) is not a win, and the
project correctly refuses to call it one.**

---

## A2. Impact questions, answered

### Q1. Does anyone get a better agent configuration out of this?

**No — not today.**

- The only genome E1 produced (`direct/concise/self_check/0.24`, seed 42) scores
  **0.5556**, *below* the hand-written baseline's **0.6111**. (**MEASURED**, C1 in Report 6)
- Workflow 1 (Report 4) can rank 12 configurations offline, and the top two tie at 1.000 —
  but that ranking is computed on `research_cache.json` (`oc/big-pickle`), which the
  project explicitly forbids pooling with the E0–E15 results, and it is 12% format noise
  (Report 2 §5).
- E15 shows the search is **flat from generation 0**: best = 0.8333 at gen 0 and at gen 9.
  Ten generations bought nothing. (**MEASURED**, Workflow 3)

**INFERRED:** there is currently no configuration EvoAgent has produced that a person
should deploy in preference to a reasonable manual default.

### Q2. Does the system *measure* anything useful?

**Yes — this is where the real value is.**

**MEASURED:**

- 1,720 provider calls across 16 experiments, all under per-batch in-session
  authorization with exact confirmation strings, ceilings, and spend records.
- 24 protected artifacts md5-pinned and verified unchanged today (1 test, passing).
- Every reported number traces to a named field in a named artifact (Workflow 3: 3/3).
- The system produced a **negative result and did not suppress it.**

**INFERRED:** EvoAgent's strongest real-world contribution is *not* an optimized agent —
it is a **rigorous, auditable harness for measuring agent-configuration experiments**,
including the discipline to say "not demonstrated" when the data says that.

### Q3. What is the measurable delta over just picking a config by hand?

**UNQUANTIFIABLE from this evidence.** The comparison that would answer it (evolution vs.
manual, same task set, multiple seeds, significant) was never run in a form that supports
the conclusion — the one attempt (E1, T18, 3 seeds) came out *negative* and the follow-up
arms (T6, 1 seed) are on a different scale.

**PLAUSIBLE BUT UNTESTED:** with a fixed evaluator (see R-01) and a single task set
across ≥5 seeds, the question is answerable. It is a *cheap* experiment relative to the
1,720 already spent.

### Q4. Does it save money, time, or toil?

| Dimension | Answer | Label |
|---|---|---|
| Monetary cost | **N/A** — local Ollama, `provider_monetary_cost: not_applicable_local_ollama` | OBSERVED |
| Latency per call | 1.2 s – 51.2 s | DESCRIPTIVE (E12) |
| Offline analysis cost | **0 calls** — Workflows 1–3 all ran for free | MEASURED |
| Human toil | High by design: every batch needs an exact in-session confirmation string | OBSERVED |
| Engineering toil | Low: 928 tests, 23 frontend tests, typecheck clean, one-command repro | MEASURED |

**INFERRED:** the project *spends* human toil to *buy* auditability. That is the right
trade for research; it is the wrong trade for a production tool, and it is why U13
("re-run any historical experiment") grades NOT YET SUPPORTED.

### Q5. Does it change anyone's behaviour outside this repo?

**No, currently.** No downstream consumer, no integration point, no published benchmark
entry, no package release. The README states "Developed as an academic minor project;
no license is asserted beyond academic use."

**INFERRED:** the realistic impact channel is **the report and the method**, not the tool.

### Q6. What would make the impact real?

Ordered by leverage:

1. **Fix the ruler** (R-01). A fitness function that is 12% format noise and saturates for
   7/12 configurations cannot produce a trustworthy optimization result. Everything else
   is downstream of this.
2. **Make the comparison valid** (R-02). One task set, ≥5 seeds, evolution vs. manual vs.
   random search, significance test. ~900 calls at the E1/E4 rate.
3. **Make the tool runnable** (R-03). A user-facing path that evaluates *one* config on
   T6/T18 without opening an experiment batch.
4. **Make the record consistent** (R-04). One E16 story across 5 documents and 4 API
   endpoints.

---

## A3. Phase 8 verdict

| Impact question | Verdict |
|---|---|
| Better agent configuration produced? | **No** |
| Useful measurement capability built? | **Yes — genuinely** |
| Honest scientific result? | **Yes — negative, and correctly reported** |
| Behaviour change outside the repo? | **None yet** |
| Path to real impact? | **Evaluator → valid comparison → runnable tool** |

**INFERRED:** EvoAgent currently matters as a *methodology demonstration*, not as a
product. Its output — a well-instrumented negative result — is exactly what a research
project is supposed to produce when the hypothesis doesn't hold. That is a legitimate and
defensible form of impact, provided the documentation tells the truth about it. Today,
for E16 and the test count, it does not (Report 6 §H).

---
---

# PART B — Phase 9: Adversarial Weak Points

Stated as an attacker / sceptical reviewer would state them. Each is graded
**CONFIRMED** (I demonstrated it), **STRUCTURAL** (follows from design), or
**POTENTIAL** (plausible, not demonstrated).

## W-01 — The fitness function can be gamed without being right
**CONFIRMED (constructed).** `ver_003` asks for a boolean verdict and scores the
substring `"false"`. Output: `TRUE because … the claim is not false.` → **score 1.0,
answer wrong.** `instr_003` accepts `maple/brightly/clockwise` for `map/bright/clock`.
`struct_003` accepts `"5432"` (string) for `5432` (int).

**Why it matters:** evolution *is* a search for scorer-satisfying outputs. An agent that
learns to emit "…is not false" gets full credit on `ver_003` forever.
**Attacker cost: zero.** *(No such output appears in the 355 real outputs — the model
didn't find it. The channel is open regardless.)*

## W-02 — The fitness function punishes good answers
**CONFIRMED on real data.** 60 of 355 correct outputs score 0 (**16.9%**). The three
`json_keys` tasks lose ~45–50% of their score to markdown fences.
**DERIVED: ~12% of measured fitness (0.1183/0.8197) is formatting, not content.**

## W-03 — The signal saturates, so selection has nothing to select on
**CONFIRMED.** 7 of 12 reconstructed configurations tie at **1.000 on T6**; top two tie at
**1.000 on T18**; E15 best is **flat 0.8333 from gen 0 to gen 9**; E14's five arms all
report **identical `best` 0.8333**.
**INFERRED:** on the metric the algorithm optimises, most of the population is
indistinguishable. Selection pressure ≈ 0 for those pairs.

## W-04 — The dashboard will promote a stray file to a completed experiment
**CONFIRMED.** I wrote one `result.json` inside the audit workspace; `rglob("result.json")`
in `registry.py` immediately reported **29 artifacts**. No allowlist, no filename pattern
beyond the basename, no provenance check at discovery time.

## W-05 — The dashboard contradicts itself about E16 in one payload
**CONFIRMED.** `/api/summary`: `distinct_experiments` ∋ E16 **and**
`blocked_experiments = ["E16"]` **and** `limitations_headline` says "0 calls" — while
`/api/experiments` returns `E16 COMPLETED, 48 calls`. Four endpoints, three answers.
(Report 5 §3.)

## W-06 — Real provider spend can be invisible
**CONFIRMED.** `failure.json` is (correctly) never a `result.json`, so
`rglob("result.json")` never sees it. **llama3_2's 54 calls do not appear in any dashboard
total.** Honest failure is penalised by invisibility. The true grand total is
**1,822** (1,720 + 48 + 54); no endpoint reports it.

## W-07 — `total_provider_calls_e0_e15` is mislabelled
**CONFIRMED (DERIVED).** Value **1,768** = 1,720 (E0–E15) **+ 48 (E16 arm1)**. The key
name is false by exactly 48.

## W-08 — The E16 story is inconsistent across five documents
**CONFIRMED.** README / experiment.md / context.md / PACKAGE_MANIFEST /
RQ_EVIDENCE_SYNTHESIS all say "never authorized, 0 calls" (RQ synthesis adds "second model
not installed"). `docs/authorization.md` §24 says EXECUTED. Report 6 §A.

## W-09 — Test count is wrong in seven places
**CONFIRMED.** 845 (README), 910 (5 docs + 2 API fields) vs **measured 928**.
`verified_on: "2026-10-06"` makes a frozen constant read as a dated measurement.

## W-10 — A cited integrity test does not exist
**CONFIRMED.** Four documents cite `test_b3_batch.py::test_protected_artifacts_intact`
("2 passed"). The real test is `test_protected_artifacts_are_unchanged` and it passes
**once**. The *claim* (24/24 md5-identical) is **true** — I verified it. The citation is
not.

## W-11 — The committed frontend bundle is stale
**CONFIRMED.** `frontend/dist` (14:25) predates `OverviewPage.tsx` (18:17) and still
prints pre-E16 text. Anyone serving `dist/` gets a false status.

## W-12 — Benchmark answers are short and closed-form, so "fitness" ≠ skill
**STRUCTURAL.** 18 tasks: a color, three words, a time, a number, a JSON object, an
exception name, a letter, an integer. No tools, no execution, no multi-turn, no
repository. README says so; the risk is that readers skip §Limitations.

## W-13 — Single seed everywhere ⇒ no inferential claim is available
**STRUCTURAL.** Only E1 (3 seeds) and E13 (k=3 re-evaluations of *one* genome) vary.
E1's three seeds returned **stdev 0.0** on `evolved_best_fitness` — three *different*
reconstructed genomes tying exactly. Honest, but it means the "3-seed replication"
carries almost no variance information.

## W-14 — The diversity mechanism was never exercised, and nearly was
**CONFIRMED.** Seed-43 follow-up reached diversity **exactly 0.5** with
`diversity_threshold = 0.5` and a **strict `<`** test (`engine.py:509`) → did not fire.
RQ-S4 remains unanswered; "never came close" would be false.

## W-15 — One task moves T6 fitness by 0.1667
**STRUCTURAL (DERIVED).** T6 = 6 tasks, mean-aggregated, 15/18 effectively binary.
A single markdown-fenced `struct_001` answer moves T6 fitness by a sixth. E15's entire
gen-0-to-gen-9 range is 0.8333 = 5/6 — **one task's worth of headroom.**

## W-16 — Authorization gates make the tool non-runnable for outsiders
**STRUCTURAL (by design, documented).** Every driver ships `*_AUTHORIZATION_GRANTED =
False`. Correct for auditability; it caps the project's impact at "evidence package".

## W-17 — Registry discovery is not reproducible across checkouts
**POTENTIAL.** Because discovery is `rglob`-based with no manifest, two checkouts that
differ by one scratch file report different artifact counts. There is no
`ARTIFACT_MANIFEST` asserting what *should* be there. (The 24-file
`PROTECTED_ARTIFACTS` dict is exactly this idea — but it covers 24 of 28 files and
none of E16.)

## W-18 — Cache-key collision risk is documented but not defended against
**POTENTIAL (documented by the project itself).** `docs/experiment.md` L385: *"the cache
key does not contain the seed, so key equality across seeds is possible in principle and
must not be relied on."* Physical per-seed files mitigate it for E1; the general design
still lacks a seed in the key.

---

## Weak-point summary

| Grade | Count | IDs |
|---|---|---|
| **CONFIRMED** (demonstrated in this audit) | **12** | W-01…W-11, W-14 |
| **STRUCTURAL** (follows from design) | **4** | W-12, W-13, W-15, W-16 |
| **POTENTIAL** (plausible, not demonstrated) | **2** | W-17, W-18 |

**The three that would actually change a conclusion if left unfixed:**

1. **W-01 + W-02 + W-03 — the metric.** Confirmed in both directions, measured at ~12%
   contamination, and demonstrably non-discriminating on T6.
2. **W-05 + W-08 — E16 truthfulness.** Four API endpoints and five documents disagree
   about whether an experiment ran and what it cost.
3. **W-06 — invisible spend.** 54 real provider calls are absent from every total.

---
---

# PART C — Phase 10: Prioritized Recommendations

Ordered by **(impact on validity) × (effort⁻¹)**. Nothing here modifies a historical
`result.json`; nothing requires re-running E0–E15.

## Tier 1 — Correctness of the record (do first; hours, not days)

### R-01 — Make the scorer format-tolerant *(highest leverage in the project)*
**Fixes:** W-01, W-02, W-03, W-12, Report 3's plateau finding.

In `src/evoagent/evaluation/evaluator.py`:
- `_normalize`: also strip markdown fences (```` ```json ````), backticks, surrounding
  quotes, and leading `Answer:`/`**bold**` wrappers; strip a single trailing period.
- `_score_json_keys`: try `json.loads(raw)`; on failure, extract the first `{...}` block
  and retry **before** returning 0.
- `_score_contains`: match on **word boundaries** (regex `\b`), not raw substring —
  this closes the `maple`/`brightly`/`clockwise` and `not false` channels.
- `_value_key`: stop using `str()` for scalars — require `type(expected) == type(actual)`
  (or numeric-aware comparison), closing the `"5432"` channel.

**Expected effect (DERIVED, from `probes/format_sensitivity_counterfactual.txt`):**
mean score on real outputs 0.8197 → 0.9380; the three `json_keys` tasks 0.50/0.55/0.50 →
0.90/0.95/0.95; `ver_002` 0.50 → 0.90.

> **Crucial constraint:** changing the evaluator **invalidates comparability with E0–E15.**
> Do it as a versioned change: bump a `scorer_version`, keep the shipped evaluator
> available as `EvaluatorV1`, and record the version in every new artifact. Never recompute
> historical numbers.

### R-02 — Repair the E16 record everywhere *(5 documents + 3 API strings)*
**Fixes:** W-05, W-08, Report 6 §A.

Replace, in `README.md` (L282, L310), `docs/experiment.md` (L19, L31, L405, L407, matrix
row), `context.md` (L101, L105, L130, L131, L171, L201, L207, L215, L228),
`docs/PACKAGE_MANIFEST.md` (L8, L123, L206 area) and
`results/final/final_research/RQ_EVIDENCE_SYNTHESIS.md` (L34, L38, L142–150, L171):

> **E16 — PARTIALLY EXECUTED (2026-10-06, `docs/authorization.md` §24).**
> Batch B6 authorized in-session; confirmation string SPENT.
> Arm 1 `qwen2.5:1.5b` **COMPLETED** — 48/99 calls, best 0.8333, mean 0.7604.
> Arm 2 `llama3.2` **INCOMPLETE** — 54/99 calls used (51 ok, 3 non-retryable
> `TimeoutError`), 4/4 generations run, no `result.json`.
> **Cross-model conclusions remain unavailable** (§25 recovery prepared, never typed;
> validity rule 7).

In `src/evoagent/dashboard/content.py`:
- **line 412**: `blocked_experiments: []` (or `["E16_ARM2"]`) — E16 is not blocked as a
  whole; its *recovery* is unauthorized.
- **line 320** and **line 429**: replace the "PREPARED / NOT AUTHORIZED / NOT EXECUTED
  (§24, 0 calls)" strings with the text above (lines 92–96 already have it — reuse).
- **line 557**: update the stale comment.

### R-03 — Fix the two wrong numbers
**Fixes:** W-06, W-07, W-09.

- `content.py:394`: rename `total_provider_calls_e0_e15` → `total_provider_calls` and
  emit **both** `e0_e15: 1720` and `e16: 48` and `grand_total: 1822`.
- Discover `failure.json` alongside `result.json` so honest failures are counted
  (they carry `llm_execution.budget_used_calls`).
- Set `test_suite.passed = 928` (and add `full_collection: 931`), or — better — delete the
  constant and print the live value.
- `README.md` L112 area: 845 → 928.
- Sweep the other 5 documents claiming 910.

### R-04 — Rebuild the frontend bundle
**Fixes:** W-11. `npm --prefix frontend run build`. Trivial; makes `dist/` match `src/`.

### R-05 — Fix the broken integrity citation
**Fixes:** W-10. In `INTEGRITY_AUDIT.md` (L201, L230), `RQ_EVIDENCE_SYNTHESIS.md` (L197)
and `docs/architecture.md` (L269), replace
`tests/experiments/test_b3_batch.py::test_protected_artifacts_intact` →
`::test_protected_artifacts_are_unchanged`, and "2 passed" → "1 passed".
Optionally *add* a second test so the "2" becomes true.

---

## Tier 2 — Make the evidence stronger (days)

### R-06 — Close the E16 loop
Run the §25 recovery sheet for the `llama3.2` arm (3 non-retryable timeouts, 45 calls of
headroom remain). This converts RQ-XMODEL from **BLOCKED** to **ANSWERABLE** and is the
cheapest unanswered research question in the matrix. Requires in-session authorization —
prepare the sheet, do not execute without it.

### R-07 — One task set, multi-seed, significance
The experiment the project actually needs: **manual baseline vs. evolution vs. random
search on T18, ≥5 seeds, same evaluator version, with a paired test.** At E1/E4 rates
this is roughly 900–1,200 calls. It directly answers RQ-1 with inferential force instead
of "not demonstrated".

### R-08 — Instrument the discrimination problem
Add a **per-generation distinct-fitness count** and a **saturation warning** (e.g. warn
when >50% of the population shares `best`). W-03 shows the algorithm is running on a
plateau and nothing in the output says so.

### R-09 — Make discovery manifest-based
Replace bare `rglob("result.json")` with an explicit `ARTIFACT_MANIFEST` (path, expected
md5, status, batch) — the same idea as `PROTECTED_ARTIFACTS`, extended from 24 → all
files including E16 and `failure.json`. Fixes W-04 and W-17 and makes the dashboard
count reproducible across checkouts.

---

## Tier 3 — Make it useful to someone else (weeks)

### R-10 — A single-config evaluation command
Workflow 1 already does this offline. Productise it:
```
python -m evoagent.eval --genome '<json>' --task-set T6 --input-cache results/research_cache.json
```
Zero provider calls, no authorization batch, and it directly answers U9. This is the
smallest change that turns EvoAgent from *evidence package* into *tool*.

### R-11 — A tool layer, or drop the claim
`tool usage NOT EVALUABLE` is honest today (W-12). Either add a narrow tool interface so
the benchmark can grow past 18 closed-form items, or state plainly that EvoAgent is a
short-answer configuration tuner and not an SWE agent optimizer.

### R-12 — Seed in the cache key
`docs/experiment.md` L385 already flags the risk (W-18). Adding `seed` to the key
removes a documented methodological hazard for all future runs.

---

## Prioritization matrix

| ID | Effort | Validity impact | Blocks | Priority |
|---|---|---|---|---|
| **R-01** evaluator fix (versioned) | 1–2 d | **Critical** — everything downstream | R-07, any future run | **P0** |
| **R-02** E16 record repair | 2–4 h | **Critical** — false statements in 5 docs + 3 API strings | publication | **P0** |
| **R-03** call totals + test count | 1–2 h | High — 3 wrong numbers | publication | **P0** |
| **R-04** rebuild `dist/` | 5 min | Medium | — | **P0** |
| **R-05** fix test citation | 30 min | Low | — | **P1** |
| **R-06** E16 §25 recovery | 1 session + auth | High — unblocks RQ-XMODEL | RQ-XMODEL | **P1** |
| **R-09** manifest-based discovery | 0.5 d | Medium — reproducible counts | — | **P1** |
| **R-07** multi-seed T18 study | 1 session + auth | **Critical for the science** | publication-grade RQ-1 | **P2** |
| **R-08** saturation telemetry | 0.5 d | Medium | — | **P2** |
| **R-10** single-config CLI | 1 d | High for *usability* | U9 | **P2** |
| **R-11** tool layer / scope statement | design | Strategic | U14 | **P3** |
| **R-12** seed in cache key | 1 h | Low (documented) | — | **P3** |

---

## What NOT to do

- ❌ **Do not re-run E0–E15** to "fix" the numbers. The evidence is immutable and its
  negative result is correct.
- ❌ **Do not re-score historical artifacts with a new evaluator** and overwrite them.
  Version the scorer; never recompute the record.
- ❌ **Do not present the 0.8333 vs 0.6111 gap as an improvement.** Different task sets
  (validity rule 5), single seed, no significance.
- ❌ **Do not close the authorization gates** to make the tool "runnable". The gates are
  the project's best feature.
- ❌ **Do not delete `failure.json` files or the stale §23 authorization section.** They
  are incident evidence; the docs already model this correctly ("superseded by the
  artifacts", never rewritten).

---

## Part D — Phase 8/9/10 conclusion

**Impact:** EvoAgent does not yet produce a configuration anyone should deploy, and its
own primary research question has a negative answer — which it reports honestly. Its
real-world value today is as a **rigorous, fully auditable measurement harness** that
generated 1,720 authorized calls of evidence and refused to overclaim from them.

**Weak points:** 18 identified — 12 confirmed by direct demonstration. The metric (W-01
to W-03), the E16 record (W-05, W-08) and the invisible spend (W-06) are the three that
could change a reader's conclusion.

**Recommendations:** 12, tiered. Four **P0** items (R-01 to R-04) require no new provider
calls, modify no historical artifact, and would eliminate every false statement the audit
found. The single highest-leverage change in the project is **fixing the evaluator** —
with a version bump so the historical record stays exactly as it is.

---
*Evidence: Reports 1–6 of this audit; `docs/authorization.md` §24–§25; all
`results/final/**` artifacts (read-only); live API captures; live pytest runs.
Phases 8 + 9 + 10 status: COMPLETE.*
