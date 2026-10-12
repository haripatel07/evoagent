# EvoAgent — Real-World Validability Audit
## Final Report: Questions A–Q

**Project:** `~/Documents/College/Sem_7/Project/evoagent`
**Audit date:** 2026-10-08
**Budget:** 0 provider calls. 0 historical `result.json` modified. 0 model pulls.
0 cloud/paid APIs. 0 authorization gates opened. 0 commits.
**All new files isolated under** `results/final/real_world_audit/`.

**Full reports:** `01_functionality_audit.md` … `07_impact_weaknesses_recommendations.md`,
machine-readable `AUDIT_SUMMARY.json`, raw probes in `probes/`.

**Evidence labels used throughout:** MEASURED · DERIVED · OBSERVED · INFERRED ·
POTENTIAL · UNSUPPORTED.

---

## A. Does the system actually work?

**Yes — 10 of 11 components PASS. MEASURED.**

| Component | Result |
|---|---|
| Import + 8 submodules | PASS |
| Benchmark load (18 tasks / 6 categories) | PASS |
| Genome build + validation rejection | PASS |
| Population factory (seeded) | PASS |
| Evaluator scoring contracts (5/5) | PASS |
| Fitness aggregation (0.0 / 1.0 / 0.5) | PASS |
| Evolution loop (pop 4, gens 3) | PASS |
| Result persistence | PASS |
| Artifact registry (28 records) | PASS |
| Dashboard API (8/8 GET → 200) | PASS |
| **React bundle freshness** | **FAIL** |

Isolated `python -m evoagent` run produced a **byte-identical**
`review1_result.json` (md5 `930630393618d801032eec055f37b13f`, equal to the pinned test
value) without touching the historical file. `npm run typecheck` PASS, `npm test` 23 PASS.
Headless Chromium rendered **7/7** routes.

**The one failure:** `frontend/dist` (built 14:25) predates `OverviewPage.tsx` (18:17)
and still prints pre-E16 text.

---

## B. Does the test suite pass?

**Yes — 928 passed** (documented command `pytest -q --ignore=tests/repo/test_evaluation.py`),
**931 passed** under `--import-mode=importlib`. **MEASURED.**

But **seven places report a wrong number**: README says **845**; the dashboard's
`test_suite.passed` (both `/api/summary` and `/api/system`) plus
`PACKAGE_MANIFEST`, `review1_demo`, `review1_evidence` and `context.md` all say **910** —
next to a field `verified_on: "2026-10-06"` that makes a frozen constant read as a
dated measurement.

---

## C. Does the benchmark measure what it claims to measure?

**Partly. OBSERVED.** 18 single-turn closed-form items across 6 categories — a color,
three words, a time, a number, a JSON object, an exception name, a letter, an integer.
No tools, no code execution, no repository, no multi-turn.

Scoring modes: **12 `accepted`**, **3 `contains`**, **3 `json_keys`**.
`_normalize` is exactly `value.strip().lower()` — no fence stripping, no punctuation
handling, no answer extraction.

The README says this itself: *"they measure fitness variation, not real software-engineering
skill"* and *"generated code is never executed"*. **The description is honest; the metric
name "fitness" invites more than it delivers.**

---

## D. Can the evaluator be fooled?

**Yes — 4 constructed false positives. MEASURED.** (Inputs constructed by me; the
evaluator was not modified.)

| Task | Constructed output | Score | Truth |
|---|---|---|---|
| `ver_003` | `TRUE because … the claim is not false.` | **1.0** | wrong |
| `ver_003` | irrelevant text containing "false" | **1.0** | wrong |
| `instr_003` | `maple…brightly…clockwise` | **1.0** | wrong |
| `struct_003` | `{"port": "5432"}` (string) | **1.0** | type-wrong |

`ver_003` asks for a boolean verdict but scores on the substring `"false"`; `instr_003`
scores on substrings; `_value_key` uses `str()`, so `"5432" == 5432`.

**No such output appears in the 355 real outputs I scanned (0 observed FPs)** — but
evolution applies selection pressure directly to this channel.

---

## E. Does it reject correct answers?

**Yes — 60 of 355 correct real outputs score 0 (16.9%). MEASURED.**

Dominant causes: markdown fences on the three `json_keys` tasks
(`json.loads("```json\n{…}\n```")` → 0) and whole-string equality on `accepted`
(`**12**` ≠ `12`, `The answer is C: …` ≠ `C`).

The three lowest-scoring tasks in the entire benchmark are exactly the three `json_keys`
tasks (0.50 / 0.55 / 0.50).

---

## F. How much of "fitness" is just formatting?

**≈12% overall, ≈7% on T6. DERIVED.**

| Slice | n | Shipped | Format-tolerant | Delta |
|---|---|---|---|---|
| All real outputs | 355 | 0.8197 | 0.9380 | **+0.1183** |
| T6 subset | 121 | 0.8926 | 0.9669 | +0.0744 |

Per-task: `struct_003` +0.450, `struct_002` +0.400, `struct_001` +0.400, `ver_002` +0.400.

**Label: DERIVED.** An offline format-tolerant scorer was used only to *measure*
sensitivity. **The shipped evaluator was not modified and no historical artifact was
recomputed.** Since fitness is the evolutionary objective, ~12% of the selection pressure
is applied to markdown habits.

---

## G. Are the recorded model outputs any good?

**Yes. MEASURED.** 295/355 (83.1%) correct; the scorer recorded full credit on 291
(82.0%). The correct answers are frequently *better* than their score:

```
reas_003  0.0  "**20**\n\n**Verification:** Alice is 20 and Bob is 10. … 25 + 15 = 40. ✓"
plan_003  0.0  "**C**\n\nThe full dependency chain is: **C → A → B → D → E** …"
struct_001 0.0 "```json\n{ \"name\": \"ada\", \"role\": \"programmer\" }\n```"
```

**The outputs are better than the metric.**

---

## H. Can a real user do anything useful today?

**Yes — 7 use cases DEMONSTRATED, all offline, all at 0 provider calls.**

U1 reproduce · U2 test suite · U3 browse/interrogate the record · U4 compare two arms ·
U5 rank configurations from persisted evidence · U6 trace a number to its source field ·
U7 measure output quality independent of the scorer.

**3 PLAUSIBLE** (run a new LLM experiment — gated by design; evaluate one config —
callable; detect a fitness plateau — detectable but not reported).

**6 NOT YET SUPPORTED:** cross-model generalization, diversity-preservation claims,
re-running history, production tuning, trusting `dist/`, trusting `/api/summary`.

---

## I. Did the three required workflows work offline?

**Yes, all three, 0 calls. MEASURED.**

| Workflow | Result |
|---|---|
| **1 — rank configurations** | 12 configurations fully covering T18; spread **0.333 → 1.000**; **7 of 12 tie at 1.000 on T6** |
| **2 — compare two arms** | E14 control vs `freeze_verification`: Δfinal-mean **0.25**, Δbest **0.00**, with the correct caveat *"single seed 42, descriptive only — no causal claim"* |
| **3 — provenance of a number** | E15: **3/3** field-level matches (status, best fitness, calls 84/243), evaluator mode named explicitly |

Workflow 2's refusal to convert a single-seed delta into a claim is a genuine quality
signal. **The plumbing is sound; the ruler it measures with is soft.**

---

## J. Is the dashboard truthful?

**A faithful reader with an unreliable narrator.**

**Good:** 28/28 records agree with their raw artifacts on status, calls and fitness;
`fitness_sources` tells you which field each number came from; E1's
`populations.baseline = 0.6111` is preserved; POST → 405; path traversal → 404; no
hard-coded research numbers in `frontend/src`.

**Bad — one payload contradicts itself.** `GET /api/summary` returns
`distinct_experiments ∋ E16` **and** `blocked_experiments: ["E16"]` **and**
`limitations_headline: "E16 … prepared but not authorized and not executed (§24, 0 calls)"`
— while `GET /api/experiments` returns `E16 COMPLETED, 48 calls`, and
`GET /api/research-questions` returns `E16 PARTIALLY EXECUTED`. **Four endpoints, three
answers.** Root cause: `content.py` lines 320 / 412 / 429 were never updated, while
lines 92 / 285 / 296 were.

**Also wrong:**
- `total_provider_calls_e0_e15 = 1768` — that is 1,720 + **E16's 48**; the key is false by 48.
- `failure.json` is never discovered, so **llama3_2's 54 real calls appear nowhere.**
- `/api/evidence` is frozen at 2026-09-30 (27 artifacts, 1,720 calls, `e16_status: BLOCKED`).

**True grand total across all execution: 1,822. DERIVED.**

---

## K. Are the research claims supported?

**Scorecard over the project's own documentation: MEASURED by recomputation.**

| Verdict | Count |
|---|---|
| SUPPORTED BY EVIDENCE (recomputed, matched) | 24 |
| DESCRIPTIVE ONLY | 6 |
| UNANSWERED / BLOCKED (correctly labelled) | 4 |
| IMPRECISE / OVERSTATED | 4 |
| CITATION DEFECT (claim true, source missing) | 1 cluster / 4 docs |
| PLAUSIBLE BUT UNTESTED | 1 |
| **UNSUPPORTED (false today)** | **10** |

**12 of 13 experiment-level numbers were recomputed from artifacts and matched to full
floating-point precision** — E1 (0.6111 / 0.5556 / 0.5069), E2 (0.6111), E4
(0.6111 / 0.5239197546…), E5-b (1.0), E13 (`R = 0.9358499700900416`, `stdev = 0.0320750…`,
17/18), E14 (all five `best = 0.8333`, final means 0.5833–0.8333), E15 (0.8333 flat,
84/243).

**The 10 unsupported claims are all staleness, not fabrication** — 7 about E16's
execution state, 3 about the test count. All were true when written (2026-10-06
17:27–17:43 IST) and E16 ran at 12:51 UTC the same day; `docs/authorization.md`
(20:14 IST) *was* updated and is correct.

**One citation defect:** four documents cite
`tests/experiments/test_b3_batch.py::test_protected_artifacts_intact` ("2 passed"). The
test is `test_protected_artifacts_are_unchanged` and passes once. **The underlying claim
is TRUE — I ran it: 24/24 protected artifacts md5-identical.**

---

## L. Is there reward hacking in the historical record?

**No — 0 observed in 355 real outputs. MEASURED.**
**But the channel is open and demonstrable (4 constructed FPs). POTENTIAL.**

The honest reading: the model did not exploit the scorer; the scorer would not have
stopped it.

---

## M. What is the actual measured result of the research?

**The primary hypothesis is not supported, and the project says so — in four places.**

| Comparison | Numbers | Direction |
|---|---|---|
| E1 evolution vs manual baseline (T18, 3 seeds) | 0.6111 → 0.5069 | **worse by 0.1042** |
| E4 random search (K=12) | best 0.6111, mean 0.5239 | tie with baseline |
| E5–E11 ablation arms (T6, seed 42) | best 0.8333 | **not comparable** — different task set (validity rule 5), single seed |
| E14 five arms (T6, seed 42) | all `best` 0.8333; final means 0.5833–0.8333 | `best` shows no separation |
| E15 ten generations (T6) | 0.8333 at gen 0 → 0.8333 at gen 9 | **flat** |
| E8 diversity preservation ×3 | trigger never fired, 0 immigrants | **RQ-S4 unanswered** |

Two disclosures are worth singling out as exemplary:

- **E13's target genome was *reconstructed offline*** from lineage evidence — the doc says
  so explicitly: *"reconstructed evidence, not a persisted E1 genome artifact"*.
- The seed-43 diversity arm reached **exactly 0.5** against a **strict `<` threshold**
  (`engine.py:509`) and did not fire — so "never triggered" is true while "never came
  close" would be false.

**The 0.8333-vs-0.6111 gap that looks like a win is not a win** — T6 vs T18, single seed,
no significance. The project correctly refuses to call it one.

---

## N. What are the worst weak points?

**18 found: 12 CONFIRMED, 4 STRUCTURAL, 2 POTENTIAL.** The three that could change a
reader's conclusion:

1. **The metric (W-01/02/03).** Confirmed gameable in 4 ways, confirmed to punish correct
  answers 16.9% of the time, confirmed to be ~12% format noise, and confirmed to
  **saturate** — 7/12 configurations tie at 1.000 on T6 and E15's best never moves off
  0.8333. An evolutionary algorithm optimising a plateau selects nothing.
2. **E16 truthfulness (W-05/08).** Four API endpoints and five documents disagree about
  whether an experiment ran and what it cost.
3. **Invisible spend (W-06).** `failure.json` is never discovered, so llama3_2's 54 real
  provider calls appear in **no** total anywhere in the project.

Runners-up: stale `dist/` (W-11), wrong test count in 7 places (W-09), a citation to a
test that does not exist (W-10), `rglob` promoting any stray `result.json` to a completed
experiment (W-04, demonstrated — my own probe file inflated the count to 29 before I
renamed it).

---

## O. What should be fixed first?

Four **P0** items — **no new provider calls, no historical artifact touched:**

| ID | Fix | Effort |
|---|---|---|
| **R-01** | Make the scorer format-tolerant: fence/backtick stripping in `_normalize`, extract `{…}` before failing `json.loads`, word-boundary matching in `contains`, type-aware `_value_key`. **Bump `scorer_version`; keep `EvaluatorV1`; never recompute history.** | 1–2 d |
| **R-02** | Repair the E16 record in 5 documents + `content.py` lines 320/412/429 from `docs/authorization.md` §24–§25 | 2–4 h |
| **R-03** | Rename `total_provider_calls_e0_e15` → emit `e0_e15: 1720`, `e16: 48`, `grand_total: 1822`; discover `failure.json`; set test count to 928 | 1–2 h |
| **R-04** | `npm --prefix frontend run build` | 5 min |

Then P1: fix the test citation (R-05), run E16 §25 recovery under a fresh sheet (R-06),
manifest-based artifact discovery (R-09).
Then P2: the experiment the project actually needs — **one task set, ≥5 seeds, evolution
vs. manual vs. random, with a paired significance test** (R-07); saturation telemetry
(R-08); a 0-call single-config CLI (R-10).

**Explicitly do not:** re-run E0–E15; re-score history and overwrite it; present 0.8333 vs
0.6111 as an improvement; remove the authorization gates; delete `failure.json`.

---

## P. Did this audit change anything it shouldn't have?

**No. Verified.**

- **0** provider calls; **0** model pulls; **0** cloud/paid APIs; **0** authorization
  gates opened; **0** commits or pushes.
- **0** historical `result.json` modified — all `results/final/**/result.json` mtimes
  predate this audit.
- **Evaluator unmodified** — the format counterfactual ran offline and is labelled
  DERIVED throughout.
- **24/24 protected artifacts still md5-identical** — verified by running
  `tests/experiments/test_b3_batch.py::test_protected_artifacts_are_unchanged` (1 passed).
- **Every new file lives under `results/final/real_world_audit/`.** Two accidental
  side-effects of probing were caught and reverted:
  1. my probe's `result.json` was auto-discovered (29 artifacts) → renamed to
     `demo_run.json`, count back to **28**;
  2. a relative `save_result` from cwd `results/` created a nested `results/results/` tree
     → removed, byte-identical to `demo_run.json`.
  Both are reported as findings (W-04), not hidden.

---

# Q. Why does EvoAgent's output matter in real life?

**Honest answer: today, not as an optimizer — as an instrument.**

### What it does not do

It does not produce a configuration anyone should deploy. Its own primary hypothesis
evolved *worse* than a hand-written default (0.5069 vs 0.6111), a ten-generation run
improved nothing (0.8333 flat from gen 0 to gen 9), and its diversity mechanism never
fired. **And it says all of that, unspun, in four separate documents.** That refusal to
spin a negative result is the rarest and most valuable thing in this repository.

### What it does do

1. **It turns "which agent config is better?" from an opinion into a measurement.**
  1,720 authorized provider calls across 16 experiments, every one under an exact
  in-session confirmation string with a ceiling and a spend. Every number a reader sees
  traces to a named field in a named artifact — verified 3/3 on E15, 28/28 across the
  whole dashboard.

2. **It is an auditable negative result.** A published "we tried evolution and it did not
  beat a careful manual default on this task set, single seed, no significance" is real
  knowledge. Most projects bury that. This one put it in the README headline, the
  experiment matrix, the RQ synthesis and the dashboard simultaneously.

3. **It demonstrates the discipline the field lacks.** Closed gates, immutable history,
  24 md5-pinned artifacts verified unchanged *today*, `failure.json` written instead of a
  fake `result.json`, superseded authorization sections preserved rather than rewritten,
  and an explicit statement that E13's target genome was **reconstructed offline** rather
  than persisted.

4. **Its offline layer is genuinely free.** Three real workflows — rank configurations,
  compare arms, trace a number to its source — ran at **0 provider calls**. Anyone with
  this repository can audit the science without spending a cent.

### What stands between it and mattering more

The measurement is currently too soft to support the conclusion it is aimed at: **~12% of
fitness is formatting, 16.9% of correct answers are rejected, 4 tasks are gameable by
construction, and 7 of 12 configurations are indistinguishable on T6.** Fix the ruler
(versioned, without touching history), run one properly powered multi-seed comparison on
a single task set, and the same harness that produced an honest "not demonstrated" can
produce an answer with inferential force.

### The one-sentence version

> **EvoAgent does not yet tell you which agent configuration to use — it tells you, with
> unusual rigor, that nobody has shown one is better, and it hands you every artifact
> needed to check that claim yourself. That is a real, if modest, contribution; the next
> real contribution is making the ruler precise enough to settle the question.**

---

## Audit closure

| Item | Status |
|---|---|
| 10 phases | COMPLETE |
| 7 reports + `AUDIT_SUMMARY.json` + this report | written under `results/final/real_world_audit/` |
| Historical artifacts | untouched (24/24 md5-identical) |
| Provider calls / pulls / cloud / gates / commits | 0 / 0 / 0 / 0 / 0 |
| Dashboard server | stopped at audit close |

*Evidence: `probes/*`, all `results/final/**` artifacts (read-only),
`docs/authorization.md` §24–§25, live API captures, live pytest runs, headless Chromium renders.*
