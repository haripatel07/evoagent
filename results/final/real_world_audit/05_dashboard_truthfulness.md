# Report 5 — Dashboard Truthfulness (Phase 6)

**Scope:** does every number and status the dashboard shows match the underlying evidence?
**Method:** every read endpoint queried and cross-checked against raw `result.json` /
`failure.json` files, against `docs/authorization.md`, against the README and
`docs/experiment.md`, and against a live re-run of the test suite.
**Call budget:** 0 provider calls. Server: `python -m evoagent.dashboard.api_server` on
`http://127.0.0.1:8791` (started for this audit; shut down at the end of the audit).

Evidence labels: **MEASURED** = queried/ran in this audit; **OBSERVED** = read from source
or artifact; **DERIVED** = arithmetic over those.

---

## 1. Endpoint inventory (MEASURED)

| Endpoint | Status | Notes |
|---|---|---|
| `GET /api/health` | 200 | |
| `GET /api/summary` | 200 | **contains internal contradictions — §3** |
| `GET /api/experiments` | 200 | 28 records |
| `GET /api/experiments/{id}` | 200 | exposes `fitness_sources` + `populations` — good |
| `GET /api/research-questions` | 200 | 7 RQs |
| `GET /api/evidence` | 200 | **frozen at 2026-09-30 — §5** |
| `GET /api/limitations` | 200 | **stale E16 string — §3** |
| `GET /api/system` | 200 | **stale test count — §4** |
| `POST` (any write) | **405** | read-only confirmed |
| Path traversal `/api/../../etc/passwd` | **404** | no traversal — good |

**Security posture: correct.** Read-only, allowlisted, no traversal, no write verbs.

---

## 2. API vs. raw artifact agreement (MEASURED)

Every one of the 28 discovered records was compared against its source file:

| Check | Result |
|---|---|
| `status` matches raw artifact | **28/28** |
| `calls.used` matches `llm_execution.budget_used_calls` | **28/28** |
| `fitness.best` matches `fitness.best` | **28/28** (where present) |
| `experiment` id matches artifact | **28/28** |

Six records initially looked mismatched (E0, E1, E12 and three multi-arm shapes). All six
are **schema differences correctly normalized** by `src/evoagent/dashboard/schema.py`
(E1 aggregates three seeds; E12 is analysis-only with `budget_used_calls = null`;
E0 nests under `metadata`). **No genuine value disagreement was found.**

**Verdict: for the numbers it shows, the API is faithful to the artifacts.**

**Bonus positive (MEASURED):** E1's detail view correctly exposes the central RQ-1
comparison that a careless implementation would have dropped:

```json
"populations": {
  "baseline": {"overall_mean_score": 0.6111111111111112, "label": "manual_baseline"},
  "initial":  {"overall_mean_score": 0.5555555555555556, "generation": 0},
  "evolved":  {"overall_mean_score": 0.5069444444444444, "generation": 2}
},
"fitness_sources": {
  "best": "repeated_runs.evolved_best_fitness.mean (3 seeds)",
  "final_generation_mean": "evolved_population.overall_mean_score"
}
```

`fitness_sources` telling the reader *which field a number came from* is exemplary
transparency. This is the single best design decision in the dashboard.

---

## 3. CRITICAL — one payload contradicts itself about E16 (MEASURED)

`GET /api/summary` on 2026-10-08 returns, **simultaneously**:

```json
"completed_experiments": 16,
"distinct_experiments": ["E0","E1",...,"E15","E16", ...],   // E16 present
"blocked_experiments": ["E16"],                              // E16 blocked
"blocked_count": 1,
"limitations_headline": [
  ...,
  "Cross-model evidence (E16) is prepared but not authorized and not executed
   (docs/authorization.md §24, 0 calls)."                      // 0 calls
]
```

while `GET /api/experiments` returns:

```json
{"experiment": "E16", "status": "COMPLETED", "calls": {"used": 48, "max": 99},
 "fitness": {"best": 0.8333333333333334}}
```

and `GET /api/research-questions` returns:

```json
{"id": "RQ-XMODEL",
 "status_label": "E16 PARTIALLY EXECUTED (qwen1_5b COMPLETED, llama3_2 INCOMPLETE;
                  §25 recovery prepared)"}
```

and `GET /api/limitations` returns:

```json
{"title": "Cross-model evidence unavailable",
 "detail": "... E16 is PREPARED / NOT AUTHORIZED / NOT EXECUTED
             (docs/authorization.md §24, 0 calls) ..."}
```

**Four endpoints, three different answers about E16.**

### 3.1 Root cause located in source (OBSERVED)

`src/evoagent/dashboard/content.py` was updated after E16 executed — but only *partly*:

| Line | Content | Correct? |
|---|---|---|
| 92–96 `EXPERIMENT_NOTES["E16"]` | "qwen1_5b arm COMPLETED (48/99 calls, best 0.8333, mean 0.7604); llama3_2 arm INCOMPLETE (54/99 calls used, 3 non-retryable TimeoutError rejections, no result.json; recovery §25 prepared, not executed)" | ✅ **correct** |
| 285 `RQ-XMODEL.status_label` | "E16 PARTIALLY EXECUTED (qwen1_5b COMPLETED, llama3_2 INCOMPLETE; §25 recovery prepared)" | ✅ **correct** |
| 296–297 limitations detail | "E16 arm2 incomplete; cross-model claims require both arms completed" | ✅ **correct** |
| **320** limitations `detail` (cross-model) | "E16 is PREPARED / NOT AUTHORIZED / NOT EXECUTED (§24, **0 calls**)" | ❌ **false** |
| **412** `blocked_experiments` | `["E16"]` | ❌ **false** — E16 has a COMPLETED arm |
| **429** `limitations_headline` | "prepared but not authorized and not executed (§24, **0 calls**)" | ❌ **false** |
| 557 comment | "E16 is PREPARED / NOT AUTHORIZED / NOT EXECUTED" | ❌ stale comment |

So the file holds **both** the corrected and the stale story at the same time. The
`distinct_experiments` list is computed from the artifacts (line 393), so it correctly
includes E16, while the three hand-written strings at 320/412/429 were never updated.

### 3.2 What is actually true (MEASURED / OBSERVED)

| Fact | Evidence |
|---|---|
| E16 §24 confirmation string **was typed** | `docs/authorization.md` §24.6 heading: "ON FILE — **SPENT 2026-10-06**" |
| E16 authorization `granted = true` | `results/final/e16_crossmodel/qwen1_5b/result.json` → `authorization.granted`, `session_date: 2026-10-06T12:51:00Z` |
| Arm 1 **COMPLETED** | same file, `status: COMPLETED`, 48/99 calls, best 0.8333, mean 0.7604 |
| Arm 2 **INCOMPLETE** | `results/final/e16_crossmodel/llama3_2/failure.json`, `status: INCOMPLETE_NOT_COMPLETED`, 54/99 used, 51 ok / 3 `TimeoutError`, `result_written: false` |
| §25 recovery **not** authorized | `docs/authorization.md` §25.6 heading: "ON FILE — **NEVER BEEN TYPED**" |
| `content.py` mtime | 2026-10-07 11:33 — **after** execution, hence the partial fix |

**Timeline (INFERRED):** README (17:35 IST), `docs/experiment.md` (17:27) and
`content.py`'s stale lines were all written **before** E16 ran at 18:23 IST on 2026-10-06.
`docs/authorization.md` (20:14) and `content.py` (2026-10-07) were updated afterwards —
`authorization.md` fully, `content.py` only at lines 92/285/296.

### 3.3 The same staleness in the prose docs (OBSERVED)

| File | mtime | Claim | Status |
|---|---|---|---|
| `README.md` L282 | 2026-10-06 17:35 | "The sheet's exact confirmation string has **never been typed** … E16 PREPARED / NOT AUTHORIZED / NOT EXECUTED, **0 provider calls**" | ❌ false |
| `README.md` L310 | "prepared but not authorized and not executed … no claim generalizes until E16 runs" | ❌ false (partially executed) |
| `docs/experiment.md` L19/31/405/407 | 2026-10-06 17:27 | same "never been typed / 0 provider calls" | ❌ false |
| `context.md` L101/131/201/228 | 2026-10-06 17:35 | same | ❌ false |
| `docs/PACKAGE_MANIFEST.md` L8/123/206 | 2026-10-06 17:43 | same | ❌ false |
| `results/final/final_research/RQ_EVIDENCE_SYNTHESIS.md` L34 | 2026-09-30 | "E16 🟡 BLOCKED / UNPERFORMED — Second model not installed" | ❌ doubly false (model **was** installed **and** E16 ran) |
| `docs/authorization.md` §24 | 2026-10-06 20:14 | "EXECUTED 2026-10-06" | ✅ **authoritative** |
| `content.py` L92/285/296 | 2026-10-07 11:33 | "PARTIALLY EXECUTED" | ✅ correct |

**The authoritative document (`docs/authorization.md` §24/§25) is right. The derived
summaries (README, experiment.md, context.md, PACKAGE_MANIFEST, RQ synthesis,
3 lines of content.py) are wrong.**

**What is *still* correctly stated everywhere:** cross-model conclusions remain
**unavailable**, because arm 2 never completed. The error is not in the conclusion —
it is in the *stated reason and call count*.

---

## 4. Provider-call totals: three different numbers (MEASURED / DERIVED)

| Source | Value | Scope | Correct? |
|---|---|---|---|
| `README.md`, `docs/experiment.md`, `context.md` | **1,720** | "E0–E15, 27 completed `result.json`" | ✅ **correct for its stated scope** (sum of 27 records = 1,720, verified) |
| `GET /api/summary → total_provider_calls_e0_e15` | **1,768** | label says E0–E15 | ❌ **mislabeled** — 1,768 = 1,720 + **E16 arm1's 48** |
| `GET /api/evidence → totals.total_provider_calls_e0_e15` | **1,720** | label says E0–E15 | ✅ correct, but stale overall (see §5) |
| **True grand total of provider work** (DERIVED) | **1,822** | 1,720 + 48 (E16 arm1) + **54 (E16 arm2)** | arm2 lives in `failure.json`, which `rglob("result.json")` **does not discover** |

**Two distinct defects:**

1. **W-06 — mislabel.** `content.py:394` computes
   `total_calls = sum(calls.used for all records)` and stores it under the key
   `total_provider_calls_e0_e15`. The sum now spans 28 records including E16, so the
   key name is false by exactly 48.
2. **W-07 — blind spot.** `registry.discover()` globs `result.json` only. An arm that
   failed honestly writes `failure.json` and **never a `result.json`** (correct design —
   documented in `/api/system.execution_model.fail_closed`). But that means the
   **54 calls llama3_2 actually spent are invisible to every dashboard number.**
   Honest failure is penalised by invisibility.

---

## 5. The Evidence endpoint is frozen at 2026-09-30 (MEASURED)

`GET /api/evidence` serves `results/final/final_research/KEY_MEASURED_RESULTS.json`
(mtime 2026-09-30 19:46) unchanged:

```json
"generated": "2026-09-30",
"totals": {
  "result_artifacts": 27,               // registry now discovers 28
  "total_provider_calls_e0_e15": 1720,  // summary says 1768
  "e16_status": "BLOCKED"               // experiments endpoint says COMPLETED
}
```

So the **same server reports 27 or 28 artifacts, 1,720 or 1,768 calls, and E16 BLOCKED or
COMPLETED, depending on which endpoint you ask.** The Evidence page is an honest
snapshot of 2026-09-30 and is clearly stamped `generated: "2026-09-30"` — but nothing
tells the reader that the neighbouring endpoints moved on.

---

## 6. Test-count claim (MEASURED vs OBSERVED)

| Claim | Value | Source |
|---|---|---|
| **Measured this audit** | **928 passed** | `pytest -q --ignore=tests/repo/test_evaluation.py` |
| **Measured (full collection)** | **931 passed** | `pytest -q --import-mode=importlib` |
| `/api/summary → test_suite.passed` | 910 | `content.py` (hard-coded) |
| `/api/system → test_suite.passed` | 910 | `content.py` (hard-coded) |
| `README.md` §Running Tests | 845 | `README.md` |
| `docs/PACKAGE_MANIFEST.md`, `docs/review1_demo.md`, `docs/review1_evidence.md`, `context.md` | 910 | those files |

`test_suite.verified_on = "2026-10-06"` sits next to the wrong number, which makes a
frozen constant read as a dated measurement. **W-02.**

---

## 7. Frontend bundle truthfulness (MEASURED)

| Artifact | Timestamp | Content |
|---|---|---|
| `frontend/dist/assets/index-CMFDIrph.js` | 2026-10-06 14:25 | still contains "E16 blocked by design", "second model not installed" |
| `frontend/src/pages/OverviewPage.tsx` | 2026-10-06 18:17 | updated source text |

`npm run typecheck` PASS, `npm test` 23 PASS, `frontend/src/**` contains **no hard-coded
research numbers** (verified by search) — the UI layer is clean. Only the committed bundle
is stale. **W-01.**

---

## 8. Registry discovery fragility (MEASURED)

`src/evoagent/dashboard/registry.py` uses `rglob("result.json")` under `results/final/`.
During this audit my own probe wrote a `result.json` into the audit workspace and the
registry immediately reported **29 artifacts** instead of 28. After I renamed it
(`demo_run.json`) the count returned to 28.

**INFERRED:** any file — a scratch run, a recovered arm, a reviewer's own experiment —
that lands under `results/final/**/result.json` is silently promoted to a "completed
experiment" on the dashboard, with no allowlist and no status filter at the discovery
layer (status filtering happens later, at line 392). **W-04.**

---

## 9. Verdict table

| # | Finding | Severity | Label |
|---|---|---|---|
| **W-01** | Committed `frontend/dist` stale; prints pre-E16 text | Medium | MEASURED |
| **W-02** | `test_suite.passed = 910` (dashboard) and `845` (README) both wrong; actual **928** | Medium | MEASURED |
| **W-03** | `/api/summary` self-contradicts: `distinct_experiments` ∋ E16 vs `blocked_experiments = ["E16"]` vs `limitations_headline` "0 calls" | **High** | MEASURED |
| **W-04** | `rglob("result.json")` promotes any stray file to a completed experiment | Medium | MEASURED |
| **W-05** | README / experiment.md / context.md / PACKAGE_MANIFEST / RQ synthesis all state E16 "never authorized, 0 calls" — false since 2026-10-06 | **High** | OBSERVED |
| **W-06** | `total_provider_calls_e0_e15 = 1768` mislabeled (includes E16's 48) | Medium | DERIVED |
| **W-07** | `failure.json` arms invisible to all dashboard totals; 54 real calls uncounted | Medium | MEASURED |
| **W-08** | Evidence endpoint frozen 2026-09-30 (27 artifacts / 1720 calls / E16 BLOCKED) disagrees with live endpoints | Medium | MEASURED |
| **W-09** | Four endpoints give three different E16 answers | **High** | MEASURED |

**Strengths worth naming:** read-only + no traversal (§1), 28/28 artifact agreement (§2),
`fitness_sources` provenance surfacing (§2), `populations.baseline` preserved (§2),
`fail_closed` design that refuses to write `result.json` on failure (§4), and three lines
of `content.py` correctly updated to "PARTIALLY EXECUTED" (§3.1).

---

## 10. Phase 6 conclusion

**The dashboard is a faithful reader with an unreliable narrator.**

Every number it *derives from an artifact* is correct (28/28). The defects are all in the
**hand-written prose constants** inside `content.py` and in the **frozen JSON snapshot**
behind `/api/evidence` — exactly the strings that were not touched when E16 executed on
2026-10-06.

The result is a server that simultaneously tells a reviewer "E16 was never authorized and
cost 0 calls" and "E16 COMPLETED with 48 calls", depending on which tab they open. For an
academic package whose entire value proposition is *auditable evidence*, that is the most
damaging class of bug it could have — and it is trivially fixable (Report 10, R-04).

---
*Evidence: live endpoint captures (this session), `src/evoagent/dashboard/content.py`,
`src/evoagent/dashboard/schema.py`, `src/evoagent/dashboard/registry.py`,
`docs/authorization.md` §24–§25, `results/final/e16_crossmodel/*`.
No artifact modified. Phase 6 status: COMPLETE.*
