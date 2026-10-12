# Remediation Report — 2026-10-09 Truth Reconciliation + Evaluator Versioning

**Generated:** 2026-10-09  
**Scope:** Focused remediation pass over the findings of the 10-phase STRICT REAL-WORLD VALIDABILITY AUDIT (`results/final/real_world_audit/`).  
**Provider calls:** 0  **Model pulls:** 0  **Cloud/paid APIs:** 0  **Authorization gates opened:** 0  
**Experiments rerun:** none  **Commits/pushes:** none  
**Historical artifacts (`result.json` / `failure.json` / `config.json` / `state.json` / caches):** none modified  
**`E16_CONFIRMATION`:** unchanged — 2,597 chars, sha256 `8c6ecc3ef53a3367…` (pinned by `test_docs_state_e16_reconciled`)  
**24 md5-pinned `PROTECTED_ARTIFACTS`:** byte-identical (MEASURED, `test_protected_artifacts_are_unchanged` + the four `…_are_byte_identical` tests)

This report is a **change record**, not a re-audit. The original audit's findings are preserved untouched in the seven numbered reports and `AUDIT_SUMMARY.json`; every new artifact lives under `remediation/`.

---

## 1. Executive summary

The audit found that the repository's *self-description* (dashboard, README, docs, test counts) had drifted from the *measured artifact record*, most seriously around E16 — a cross-model experiment that the docs still described as "PREPARED / NOT AUTHORIZED / NOT EXECUTED" even though `docs/authorization.md` §24 records it as authorized and spent on 2026-10-06. It also found the shipped evaluator is format-sensitive, producing false negatives on well-formed model outputs.

This pass did four things:

1. **Reconciled E16 provenance** against the primary artifacts (`result.json` / `failure.json` / authorization sheet), producing a corrected call ledger: **1,822 total calls** across 29 records (28 completed + 1 incomplete).
2. **Brought every current-status surface in line with the artifacts** — dashboard API + frontend, README, `context.md`, `docs/experiment.md`, `architecture.md`, `PACKAGE_MANIFEST.md`, `review1_demo.md`, `review1_evidence.md`, E16 source docstrings, and the E16 drivers' refusal text.
3. **Versioned the evaluator** so the format-tolerant successor (`v2`) can be adopted without touching historical numbers, and measured its effect by re-scoring all 355 real outputs the audit mapped.
4. **Revalidated everything end-to-end** (947 offline tests, frontend typecheck/tests/build, live dashboard smoke, protected-artifact checks) and added a **drift-guard test** so a doc can no longer quote a test count that disagrees with the measured suite.

A genuine v2 regression found by the sensitivity scan (a verdict placed after a code fence being dropped) was fixed during revalidation, not merely documented.

---

## 2. Task 1 — E16 provenance reconciliation

**Artifact:** [`01_e16_provenance_reconciliation.md`](01_e16_provenance_reconciliation.md) / [`.json`](01_e16_provenance_reconciliation.json)  
**Regenerate:** `python scripts/remediation_build_e16_reconciliation.py`

Source of truth is the arm artifacts themselves plus `docs/authorization.md` §24/§25. Explicitly *rejected* as current-truth sources: `results/final/final_research/*` (dated 2026-09-30, six days before E16 ran — kept as dated snapshots, given correction notices only), §23 (a dated BLOCKED record), and `config.json.status` / `sheet.status` (pre-execution snapshots, stale by design).

| Quantity | Value | Label |
|---|---|---|
| E0–E15 calls | **1,720** (27 `result.json`) | MEASURED |
| E16 arm `qwen1_5b` | **48/99** calls, COMPLETED, best 0.8333, mean 0.7604 | MEASURED |
| E16 arm `llama3_2` | **54/99** calls, INCOMPLETE (51 ok, 3 non-retryable `TimeoutError`), no `result.json` | MEASURED |
| E16 total | **102** | DERIVED (48 + 54) |
| Grand total | **1,822** | DERIVED (1,720 + 102) |
| Records | **29** (28 `result.json` + 1 `failure.json`) | MEASURED |
| §25 recovery | PREPARED / NOT AUTHORIZED / NOT EXECUTED — 0 calls | MEASURED |

**Call-accounting trap avoided:** only `e16_crossmodel/llama3_2/failure.json` is additive. The two superseded twins (`e4_random_search/failure.json`, 216 calls; `e11_popsize/pop_6/failure.json`, 72 calls) must not be counted — a naive glob would invent **288 phantom calls** (total 2,110). The dashboard registry now enforces the unsuperseded-`failure.json` rule in code (`registry.py::_experiment_paths`), so this cannot silently regress.

**Consequence:** cross-model conclusions remain unavailable (validity rule 7). Gates ship `False`; §25 was never typed.

---

## 3. Task 2 — Dashboard + frontend consistency

**Backend** (`src/evoagent/dashboard/`):

- `registry.py` — unsuperseded-`failure.json` rule; merges `config.json` provenance but **never** status/timestamp (those are pre-execution snapshots).
- `schema.py` — `partial` status field; `recorded_at` fallback.
- `content.py` — `research_status`, `completed_artifacts=28`, `total_artifacts=29`, `incomplete_experiments=["E16"]`, `blocked_experiments=[]`, `provider_calls {e0_e15:1720, e16_completed_arm:48, e16_incomplete_arm:54, e16_total:102, total:1822}`, `E16_STATUS_ONE_LINER`, LIMITATIONS + RQ-XMODEL rewired, `TEST_SUITE` (now **947**, verified 2026-10-09, with a `full_collection` field).

**Frontend** (`frontend/src/`): `types/api.ts`, `lib/format.ts` (+ test), `OverviewPage.tsx`, `ExperimentsPage.tsx`, `ExperimentDetailPage.tsx`, `EvidencePage.tsx`. Bundle rebuilt: `dist/assets/index-BchT3mPF.js` (583,222 B), `index-00jjcmLK.css`.

**Live smoke (MEASURED, 2026-10-09):** 9/9 GET endpoints → 200 (health, summary, experiments, both E16 arm ids, research-questions, evidence, limitations, system, SPA root); `POST /api/summary` → 405; encoded path traversal → 404; `/api/system` reports `passed: 947`; `/api/summary` reports `1822 / 28 / 29 / incomplete=[E16] / blocked=[]`.

---

## 4. Task 2b — Documentation reconciliation

Every *current-status* claim was reconciled to the artifacts. Dated records were **preserved** and annotated, never rewritten in place.

| File | Change |
|---|---|
| `README.md` | Research Status intro; total-calls line (1,822); "Partially executed" E16 paragraph; limitations bullet; test count 947; growth chain extended `… → 910 → 928 → 933 → 946 → 947` |
| `context.md` | Same reconciliation + count 947 in all three places |
| `docs/experiment.md` | Cross-model row, status paragraph, matrix rows, closure block (dated BLOCKED **kept** + new "Execution update (2026-10-06, CURRENT)"), totals, limitation 3 |
| `docs/PACKAGE_MANIFEST.md` | Status header, cross-model row, totals, dashboard line, counts; new **§8.3** "What changed in the E16 execution + truth-reconciliation pass" (§8.2 preserved as a dated record) |
| `docs/architecture.md` | Reconciled status line; fixed broken citation `test_protected_artifacts_intact` → `test_protected_artifacts_are_unchanged` (audit R-05) |
| `docs/authorization.md` | Header status line + header E16 sentence + §22 Future-Eligibility line + §23 superseded pointer (now points to §24 EXECUTED + §25). **§23/§24/§25 bodies untouched.** |
| `docs/review1_demo.md`, `docs/review1_evidence.md` | Dated provenance notes extended; test count 947 |
| `results/final/final_research/{LIMITATIONS_AND_UNAVAILABLE,RQ_EVIDENCE_SYNTHESIS}.md` | Correction notices added at top; bodies untouched |
| `results/final/final_research/CORRECTION_NOTICE_2026-10-09.md` | New, covering the dated CSV/JSON snapshots |
| `src/evoagent/experiments/e16_crossmodel.py` | Docstring Status → PARTIALLY EXECUTED |
| `scripts/run_e16.py` | Docstring + `_refuse` message (§24 SPENT, §25 required) |
| `scripts/preflight_e16.py` | Docstring + check-17 needles/message retargeted |
| `tests/experiments/test_e16_preparation.py` | Docstring; `test_docs_state_e16_prepared` → `test_docs_state_e16_reconciled` with new needles |

The two remaining `910` references (`docs/authorization.md` §25, `PACKAGE_MANIFEST` §8.2) are **dated historical rows** and were deliberately left alone.

---

## 5. Task 3 — Versioned evaluator

- `evaluation/result.py` — `scorer_version: str = Field(default="v1")` on `EvaluationResult`.
- `evaluation/evaluator.py` — **methods byte-identical**; only an `EvaluatorV1 = Evaluator` alias appended. v1 remains the default in every runner.
- `evaluation/evaluator_v2.py` (new) — `SCORER_VERSION = "v2"`; fence/inline-code stripping, `Answer:` prefix removal, emphasis/quote stripping, whitespace collapse; word-boundary `contains`; type-aware equality; JSON `{…}` extraction. Stamps `scorer_version="v2"` on every result.
- `tests/evaluation/test_evaluator_v2.py` (new) — v1-preservation, ≥4 constructed false-positives closed, ≥12 constructed false-negatives closed, residual `ver_003` negation risk documented, no-new-FP, non-JSON violation, fail-closed, `scorer_version`, **plus the fence-trailing-verdict regression test added during Task 4**.

`ver_003`'s negation/irrelevance channel is a **documented residual contract gap** (`KNOWN_LIMITATIONS`) — the fix belongs in the benchmark contract (`accepted` verdict token), not the evaluator.

---

## 6. Task 3b — Offline sensitivity artifact

**Artifact:** [`02_evaluator_sensitivity.md`](02_evaluator_sensitivity.md) / [`.json`](02_evaluator_sensitivity.json)  
**Regenerate:** `python scripts/remediation_evaluator_sensitivity.py`

All **355** real outputs the audit mapped (from `research_cache.json` + `e0_cache.json`) were re-scored offline with both scorers. The script **asserts v1 reproduces the audit's recorded per-output scores exactly** before computing anything — it does (overall v1 = **0.8197**, matching the audit's DERIVED figure).

| Slice | n | v1 mean | v2 mean | Delta |
|---|---|---|---|---|
| All mapped real outputs | 355 | 0.8197 | **0.9718** | **+0.1521** |
| T6 subset (every ablation's set) | 121 | 0.8926 | **0.9835** | **+0.0909** |

Full-credit count **291 → 345**; false negatives **64 → 10**; **54 closed, 0 regressions**, 0 unrescorable outputs. All 10 remaining false negatives are `accepted`-mode alias gaps (a differently worded correct answer still scores 0) — documented in `KNOWN_LIMITATIONS`, not a formatting bug.

Every counterfactual number is labelled **DERIVED**; per-output scores are **MEASURED**. v2 is **not** the default and no historical artifact was recomputed.

**Note on the audit's own DERIVED figure (0.8197 → 0.9380):** the audit's hypothetical "tolerant scorer" was a rough estimate. v2 measured here is stricter (word-boundary matching, type-strict equality), so it lands higher (0.9718) while closing the same channels — reported explicitly rather than quietly reconciled.

### 6.1 Regression found and fixed during revalidation

The first sensitivity run reported **1 regression** on `ver_003`: an answer that shows a Python code block and then states `**FALSE**` scored 1.0 under v1 but 0.0 under v2. Root cause (MEASURED): `_strip_code_format` returned **only the body of the first fenced block**, discarding all surrounding prose — so the trailing verdict was lost.

Fix: splice the fence body back into the surrounding text instead of replacing the whole string (`evaluator_v2.py::_strip_code_format`). Re-run result: **0 regressions**, v2 mean 0.9690 → **0.9718**, remaining FNs 11 → **10**. A regression test (`test_a_verdict_after_a_code_fence_is_not_lost_by_fence_stripping`) pins the corrected behaviour using the exact output from the scan.

---

## 7. Task 4 — Full revalidation (MEASURED, 2026-10-09)

| Check | Result |
|---|---|
| `pytest -q --ignore=tests/repo/test_evaluation.py` | **947 passed**, 4 pre-existing Pydantic warnings |
| Full collection | 947 collected + 1 pre-existing collection error (`tests/repo/test_evaluation.py`, intentionally kept) |
| `npm --prefix frontend run typecheck` | PASS (no output) |
| `npm --prefix frontend run test` | **26 passed** (2 files) |
| `npm --prefix frontend run build` | PASS — `index-BchT3mPF.js` 583.22 kB, `index-00jjcmLK.css` 7.76 kB |
| Dashboard GET endpoints | **9/9 → 200** |
| `POST /api/summary` | **405** (read-only API) |
| Path traversal (`..%2f..%2fconfig.json`) | **404** |
| SPA routes (`/`, `#/`, `#/experiments`, E16 arm detail, `#/evidence`, `#/questions`, `#/system`) | **7/7 → 200** |
| `test_protected_artifacts_are_unchanged` + 4 × `…_are_byte_identical` | **5/5 pass** — 24/24 md5-pinned artifacts unchanged |
| `test_docs_state_e16_reconciled` | pass — needle set now validates "PARTIALLY EXECUTED" |
| `E16_CONFIRMATION` | 2,597 chars, sha256 `8c6ecc3ef53a3367…` — **unchanged** |
| `tests/evaluation/` | **36 passed** (v1 preservation + adversarial + fence regression) |

**Test-count drift guard (new):** `tests/dashboard/test_content.py::test_every_current_status_doc_quotes_the_same_test_count` reads the measured count from `content.TEST_SUITE["passed"]` and asserts every current-status document (README, `context.md`, `PACKAGE_MANIFEST.md`, `review1_demo.md`, `review1_evidence.md`) quotes that same number in an accepted phrasing. Dated history (growth chains, superseded provenance notes) is explicitly allowed. This is the structural fix for the audit's "test count drifts and nobody notices" finding.

---

## 8. Change inventory

- **28 modified files**, **+1,338 / −146** lines (`git diff --stat`).
- **21 new untracked paths**, including: `src/evoagent/evaluation/evaluator_v2.py`, `tests/evaluation/test_evaluator_v2.py`, `scripts/run_e16.py`, `scripts/run_e16_llama3_recovery.py`, `scripts/preflight_e16.py`, `scripts/preflight_e16_recovery.py`, `src/evoagent/experiments/e16_crossmodel.py`, `src/evoagent/experiments/e16_llama3_recovery.py`, `tests/experiments/test_e16_preparation.py`, `tests/experiments/test_e16_llama3_recovery.py`, `results/final/e16_crossmodel/` (the historical E16 artifacts), `results/final/real_world_audit/` (the audit), and the `scripts/remediation_*.py` change-record scripts.
- **Nothing committed.** The working tree is left for review.

---

## 9. What this pass deliberately did NOT do

- No LLM/provider call, no model pull, no cloud/paid API, no network beyond `127.0.0.1` dashboard smoke.
- No authorization gate opened; `run_e16.py` and `run_e16_llama3_recovery.py` still refuse (§24 SPENT; §25 requires a fresh typed confirmation).
- No experiment rerun; no historical `result.json` / `failure.json` / `config.json` / `state.json` / cache read for mutation or written.
- `E16_CONFIRMATION` byte-identical; §23/§24/§25 bodies byte-identical.
- `results/final/final_research/*` bodies byte-identical (correction notices added alongside, not inside).
- Original audit reports in `results/final/real_world_audit/` (01–07, `AUDIT_SUMMARY.json`, `FINAL_ANSWER_A_TO_Q.md`, `probes/`) untouched.
- v1 evaluator methods byte-identical; v2 not wired into any runner.

---

## 10. Residual known limitations (unchanged from `KNOWN_LIMITATIONS` / audit)

1. **`ver_003` negation/irrelevance channel** — a `contains` contract scores on the token `false`, so an answer stating the opposite verdict, or an irrelevant answer merely mentioning the word, still scores 1.0 under **both** v1 and v2. Fix belongs in the benchmark contract.
2. **`accepted` mode alias gaps** — a correctly worded but unlisted phrasing still scores 0 (10 of the 355 real outputs).
3. **E16 cross-model conclusions unavailable** until the §25 recovery is authorized and both arms complete.
4. **Single-seed descriptive results**; no significance tests.
5. **RQ-S4 unanswered** (diversity preservation never triggered).
6. **Cache-ON token totals unreliable** by a documented mechanism.
7. **v2 is not the default** — any new artifact scored with it must record `scorer_version="v2"`.

---

## 11. Files in this remediation directory

| File | Purpose |
|---|---|
| `01_e16_provenance_reconciliation.md` / `.json` | Task 1 — corrected E16 call ledger and provenance |
| `02_evaluator_sensitivity.md` / `.json` | Task 3b — v1 vs v2 re-score of all 355 real outputs |
| `03_final_remediation_report.md` | This report |
