# Remediation 01 — E16 Provenance and Provider-Call Accounting Reconciliation

**Date:** 2026-10-09
**Phase:** Focused remediation pass on the STRICT REAL-WORLD VALIDABILITY AUDIT
**Scope:** Task 1 — E16 provenance and provider-call accounting reconciliation.
**Read-only:** no LLM/provider calls, no model pulls, no experiment reruns, no commits, no gate changes.
**Effect on historical evidence:** none. No `result.json`, `failure.json`, `config.json`,
`state.json`, or cache file was created, edited, or deleted by this pass.
**Parent audit:** `results/final/real_world_audit/` (unmodified).

---

## 1. Purpose

The parent audit found that the repository reports at least four different, mutually
inconsistent "provider call" totals and three mutually inconsistent E16 statuses, and
that E16 arm 2 exists only as a `failure.json` that the dashboard does not discover.

This note fixes the *interpretation*, not the *evidence*. It records:

1. the authoritative source of truth for each class of fact,
2. the per-arm provenance table for E16,
3. the reconciliation of every call-count scope and every E16 status claim,
4. the deliberately-stale fields inside historical artifacts, which must be documented
   rather than edited.

---

## 2. Source-of-truth decision (evidence-backed)

| Class of fact | Authoritative source | Corroborating sources | Rejected sources |
|---|---|---|---|
| Provider-call counts | `llm_execution.budget_used_calls` inside each arm's own `result.json` / `failure.json` | cache-file entry counts; `cache_hits` + `cache_misses` arithmetic; per-arm `budget_max_calls` | derived prose in README / synthesis / manifest (written before execution) |
| Authorization provenance | `docs/authorization.md` §24 (spent) and §25 (never typed) | `authorization.granted`, `authorization.session_date`, `authorization.confirmation_string` embedded in both `config.json` files and in arm 1's `result.json` | `config.json.status`, `sheet.status`, `sheet.authorization_state` (pre-execution snapshots — see §5) |
| Batch / configuration / budget ceiling | `config.json` → `sheet.*` and `control_fingerprint.*` | `state.json` | — |
| Execution outcome (completed vs incomplete) | presence of `result.json` (completed) vs absence + `failure.json` (incomplete) | `state.json` `phase` | `config.json.status` (stale) |
| Run status in the dashboard | the artifacts, discovered live at request time | — | any hard-coded literal in `src/evoagent/dashboard/content.py` |

**Rejected, with reasons.**

* `results/final/final_research/*` (`EVIDENCE_INVENTORY.json`, `KEY_MEASURED_RESULTS.json`,
  `RQ_EVIDENCE_SYNTHESIS.md`, `LIMITATIONS_AND_UNAVAILABLE.md`, `EXPERIMENT_STATUS_MATRIX.csv`)
  were generated on 2026-09-30, six days before E16 executed. They remain correct as a
  **dated snapshot of 2026-09-30** and must not be rewritten; they are wrong only if read as
  current status. They are superseded by the artifacts for E16 facts.
* `docs/authorization.md` **§23** is an explicitly dated historical BLOCKED record.
  Per the document's own rule it is superseded by artifacts and is never rewritten.

---

## 3. Per-arm provenance table

Batch **B6**, sheet `docs/authorization.md §24`, benchmark `benchmarks/research_tasks.yaml`
(`research_tasks.yaml:f879e13aea54`), task set **T6** (6 tasks), population 4, generations 4,
seed 42, mutation `independent @ 0.2`, crossover off, elite 1, tournament 3,
diversity/lineage recording on, preservation off, cache **ON** (isolated per arm per model),
endpoint `http://localhost:11434/v1`, cloud/paid fallback **FORBIDDEN**,
per-arm ceiling 99, batch ceiling 198.

| Field | Arm 1 — `qwen1_5b` | Arm 2 — `llama3_2` |
|---|---|---|
| Directory | `results/final/e16_crossmodel/qwen1_5b/` | `results/final/e16_crossmodel/llama3_2/` |
| Files present | `result.json`, `config.json`, `state.json`, `qwen1_5b_cache.json` | `failure.json`, `config.json`, `state.json`, `llama3_2_cache.json` (**no `result.json`**) |
| Model | `qwen2.5:1.5b` | `llama3.2:latest` (the design's documented alternative; `qwen2.5:3b` never installed) |
| Role | primary | second |
| `experiment` | `E16` | `E16` |
| `batch` | `B6` | `B6` (in `config.json`; `failure.json` leaves `batch` null) |
| `experiment_id` | `f7bfb4f6-9db4-4173-833c-0136d039c66c` | null (never written — no run completed) |
| Config persisted (`config.json.persisted_at`) | `2026-10-06T12:51:00.689268+00:00` | `2026-10-06T12:53:18.905343+00:00` |
| Authorization session (`authorization.session_date`) | `2026-10-06T12:51:00.688052+00:00` | `2026-10-06T12:51:00.688052+00:00` (**same §24 session, identical string**) |
| Authorization granted | `true` | `true` (in `config.json`; `failure.json.authorization` is null) |
| Run start (derived: `total_ms` before the artifact timestamp) | `12:51:00.689` (config persisted, latency `total_ms = 138056.83` → +138.06 s) | `12:53:18.905` (config persisted, latency `total_ms = 587098.829` → +587.10 s) |
| Run end / artifact write | `result.json.timestamp = 2026-10-06T12:53:18.883838+00:00`; `state.json.updated_at = 2026-10-06T12:53:18.897169+00:00` | `failure.json.recorded_at = 2026-10-06T13:03:06.324857+00:00`; `state.json.updated_at = 2026-10-06T13:03:06.403213+00:00` |
| First failure | — | `2026-10-06T12:55:11.760498+00:00` |
| Wall clock | 138.06 s (12:51:00.689 → 12:53:18.884) | 587.42 s (12:53:18.905 → 13:03:06.325) |
| Ordering | arm 1 ran first | arm 2 ran **sequentially after** arm 1 (arm 2 config persisted 8 ms after arm 1's state write) |
| Final status | `result.json.status = COMPLETED`; `state.phase = completed` / `state.status = COMPLETED` | `failure.json.status = INCOMPLETE_NOT_COMPLETED`; `state.phase = failed` / `state.status = IN_PROGRESS`; `failure_phase = validation`; `error_type = B3BatchError` |
| `result_written` | true (result exists) | **false** |
| Budget used / max | **48 / 99** | **54 / 99** |
| Budget remaining | 51 | 45 |
| Successful / failed calls | 48 / 0 | 51 / 3 |
| Failure detail | — | 3 × `TimeoutError`, `layer=provider_call`, `category=non_retryable`, `retryable=false`, attempts `2026-10-06T12:55:11.760498`, `12:59:18.559644`, `13:02:17.764524` (+00:00) |
| `failure_counts` | — | `{"provider_call:non_retryable": 3}` (in `failure.json.llm_execution.failure_counts`; top-level `failure_counts` is null) |
| Cache hits / misses | 49 / 48 | 43 / 54 |
| Cache entries written | 48 | 51 (= successes only; failed calls write no entry) |
| Evaluation arithmetic | 4 gen × 6 tasks × 4 pop = 96 + 1 probe = 97 = 48 misses + 49 hits ✓ | 4 gen × 6 tasks × 4 pop = 96 + 1 probe = 97 = 54 misses + 43 hits ✓ |
| Distinct provider calls attributable to this arm | **48 (all fresh — cache file was created empty by this run)** | **54 (all fresh — isolated cache, model differs from every other arm)** |
| Latency | mean 2876.184 ms, median 1735.234, p95 17106.767, max 22039.67, total 138056.83 (n=48) | mean 10872.201 ms, median 4539.84, p95 47785.273, max 60063.403, total 587098.829 (n=54) |
| Tokens | available: prompt 5545, completion 739, total 6284 | available: prompt 6551, completion 1319, total 7870 |
| Fitness (as recorded) | `best 0.8333333333333334`, `final_generation_best 0.8333333333333334`, `final_generation_mean 0.75`, `mean_over_generations 0.7604166666666667` | **no `fitness` block.** Partial only: gen0 best 0.6667 / avg 0.625 / div 1.0 → gen1 0.8333 / 0.6667 / 1.0 → gen2 0.8333 / 0.6667 / 0.75 → gen3 0.8333 / 0.7917 / 0.5 (`generations_completed = 4`) |
| Lineage / diversity | recorded (`immigrant_events 0`) | not written to a result artifact (partial only) |
| Runner note | `notes`: B6 arm run; single seed 42 descriptive only; never compared against historical mock data | `failure.note`: *"Execution did not complete cleanly. This attempt never wrote result.json, the experiment is never marked COMPLETED, and the recorded call counters are the actual in-process counters at the moment of failure."* |
| Recovery state | not needed | `docs/authorization.md` §25 — **PREPARED / NOT AUTHORIZED / NOT EXECUTED**, §25.6 "ON FILE — NEVER BEEN TYPED", 0 calls, recovery pre-charges attempt-1 usage via `seed_prior_usage`, ceiling never resets |

### 3.1 Distinctness determination — no double counting

**Arm 1 ∩ arm 2 = 0 shared cache keys.** Different model ⇒ different cache hash namespace.
Arm 2 therefore consumed no arm-1 work.

**Arm 1's cache file was created empty by this run**: entries (48) == misses (48).
Isolation is enforced by `sheet.cache_policy` — *"one isolated cache file per arm and per
model, never shared across arms"* — and by `llm_guardrails.cache_path` pointing only at
`e16_crossmodel/qwen1_5b/qwen1_5b_cache.json`. No seeding code path exists.

Arm 1's 48 keys *do* content-match keys in other arms' caches (e0 12/12, e5_arm_a 24/24,
e14_control 30/54, e15 30/84, …) because those share `model + task + genome`, which is
exactly the cache-hash input. That is **expected and not double counting**: the other
experiments' 1,720 counter values are *their own* provider invocations; E16 arm 1 issued
48 *additional* invocations against its own isolated cache. Both sets are real.

Arm 2's 51 cache keys share **0** with every other cache file (different model), so all 54
of its counted calls are likewise fresh.

**Conclusion: the 1,822 figure counts real, distinct provider invocations.**

---

## 4. Provider-call accounting reconciliation

### 4.1 The four totals, and why each is different

| # | Value | Where it appears | Scope it actually measures | Verdict |
|---|---|---|---|---|
| 1 | **1,720** | `results/final/final_research/KEY_MEASURED_RESULTS.json`, `EVIDENCE_INVENTORY.json`, `RQ_EVIDENCE_SYNTHESIS.md` | 27 `result.json` artifacts = E0–E15 only, as of **2026-09-30** | Correct **as a dated snapshot**; stale as current status |
| 2 | **1,768** | `content.py` `total_provider_calls_e0_e15`; `/api/summary`; README | 1,720 + **48** = all 28 discovered `result.json` (includes E16 arm 1) | **Value correct, key wrong.** Key says `e0_e15` but includes 48 E16 calls, and omits arm 2's 54 |
| 3 | **102** | E16 only: 48 + 54 | both E16 arms | Correct; previously undiscoverable because arm 2 has no `result.json` |
| 4 | **1,822** | not reported anywhere today | 1,720 (E0–E15) + 102 (both E16 arms) | **Correct full-repository total** |

### 4.2 Reconciliation arithmetic

```
E0–E15, 27 completed result.json            = 1,720
  E0  12 | E1 417 | E2 19 | E4 217 | E5 24+42 | E6 51 | E7 42
  E8  48+48+54+48+48+42 | E9 54 | E10 42+36 | E11 24+73
  E12  0 | E13 55 | E14 54+48+54+36+48 | E15 84
E16 arm 1 (qwen1_5b,  result.json)          =    48
                                              --------
                                              = 1,768   <-- #2, currently mislabelled "e0_e15"
E16 arm 2 (llama3_2,  failure.json)         =    54
                                              --------
full repository total                       = 1,822   <-- #4, previously unreported
```

### 4.3 Superseded `failure.json` files — why only one is additive

Three `failure.json` files exist under `results/final/`:

| Path | `budget_used_calls` | `result.json` in same dir? | Counting rule |
|---|---|---|---|
| `e4_random_search/failure.json` | 216 | **yes** — `COMPLETED`, 217 calls, `2026-09-27T17:36:09+00:00` | **superseded.** 217 = 216 at failure + 1 more during recovery. Count only the `result.json` (217). Adding 216 would double count. |
| `e11_popsize/pop_6/failure.json` | 72 | **yes** — `COMPLETED_VIA_RECOVERY`, 73 calls, `2026-09-28T08:47:59+00:00` | **superseded.** Count only the `result.json` (73). |
| `e16_crossmodel/llama3_2/failure.json` | 54 | **no** | **additive.** Nothing superseded it; the 54 calls are unreported. |

> **Registry rule adopted in Task 2:** surface a `failure.json` **only when the same
> directory contains no `result.json`**. This yields exactly one new record
> (`e16_crossmodel/llama3_2`) and no double counting and no duplicate artifact ids.
> Its `budget_used_calls` counter is read as-is because `failure.json.note` states the
> counters are *"the actual in-process counters at the moment of failure."*

Naively globbing all `failure.json` would have invented 288 phantom calls (216 + 72).

---

## 5. Deliberately-stale fields inside historical artifacts — document, do not edit

These fields are **pre-execution snapshots** written by the config-persist step before any
provider call. They are historically accurate records of what was true *at persist time*
and must **not** be edited.

| Field | Value | Written at | Contradicted by | Ruling |
|---|---|---|---|---|
| `qwen1_5b/config.json.status` | `PREPARED_NOT_EXECUTED` | 12:51:00.689 | `result.json.status=COMPLETED`, `state.phase=completed` | **stale by design — do not edit** |
| `qwen1_5b/config.json.phase` | `config_persisted` | 12:51:00.689 | `state.phase=completed` | stale by design |
| `qwen1_5b/result.json.sheet.status` | `PREPARED_UNPERFORMED` | copied from sheet at run time | the very artifact it sits inside | stale by design — the sheet block is a verbatim copy of §24 as prepared |
| `qwen1_5b/result.json.sheet.authorization_state` | `PREPARED - NOT GRANTED, NOT TYPED, NOT EXECUTED` | copied from sheet | `authorization.granted=true`, `authorization.session_date`, §24.6 "SPENT" | stale by design — sheet block is a verbatim pre-execution copy |
| `llama3_2/config.json.status` | `PREPARED_NOT_EXECUTED` | 12:53:18.905 | `state.phase=failed` (it did execute, then failed) | stale by design |
| `llama3_2/config.json.sheet.authorization_state` | `PREPARED - NOT GRANTED, NOT TYPED, NOT EXECUTED` | 12:53:18.905 | `authorization.granted=true` in the same file | stale by design |
| `llama3_2/config.json.sheet.confirmation.typed_in_session` | `false` | 12:53:18.905 | `authorization.user_confirmation_received` present in the same file | stale by design |
| `llama3_2/failure.json.authorization` | `null` | 13:03:06 | `config.json.authorization.granted=true` | absent, not denied — authorization provenance lives in `config.json` and §24 |

**Nothing in §5 was modified.** They are recorded here so that any reader who notices the
contradiction has the ruling in one place.

---

## 6. E16 status reconciliation

| # | Claim | Location | Date of writing | Verdict |
|---|---|---|---|---|
| 1 | `E16 PREPARED / NOT AUTHORIZED / NOT EXECUTED (§24 on file)` | `docs/authorization.md` **§23** | 2026-09-30 | **correct as a dated historical record**, explicitly superseded by artifacts, never rewritten |
| 2 | `status = PREPARED_UNPERFORMED`, `authorization_state = PREPARED - NOT GRANTED...` | sheet block inside arm 1 `result.json`, both `config.json` | 2026-10-06 pre-execution | **stale by design** (§5) |
| 3 | `§24.6 = ON FILE — SPENT 2026-10-06`; `§24.8` execution-record table; `granted=true`, `session_date=2026-10-06T12:51:00.688052+00:00` | `docs/authorization.md` §24 + `config.json` + `result.json` | 2026-10-06 18:21–18:33 IST | **AUTHORITATIVE** |
| 4 | `§25 = PREPARED / NOT AUTHORIZED / NOT EXECUTED`, `§25.6 = ON FILE — NEVER BEEN TYPED`, 0 calls | `docs/authorization.md` §25 | 2026-10-06 | **AUTHORITATIVE for the recovery** — the recovery genuinely has never run |
| 5 | `EXPERIMENT_NOTES["E16"]`, RQ-XMODEL status, `conclusion` | `content.py` L92–96, L285, L296 | 2026-10-07 | **already corrected** — accurately states arm 1 COMPLETED / arm 2 INCOMPLETE |
| 6 | `limitations_headline[2]`: *"Cross-model evidence (E16) is prepared but not authorized and not executed (§24, 0 calls)"* | `content.py` L429 | stale | **FALSE — must fix (Task 2)** |
| 7 | `limitations` detail: *"E16 is PREPARED / NOT AUTHORIZED / NOT EXECUTED (docs/authorization.md §24, 0 calls)"* | `content.py` L320 | stale | **FALSE — must fix (Task 2)** |
| 8 | `blocked_experiments: ["E16"]` contradicting `distinct_experiments ∋ E16` and `completed_artifacts: 28` | `content.py` L412 | stale | **self-contradictory — must fix (Task 2)** |
| 9 | `blocked_count: 1` | `content.py` L413 | stale | must become `incomplete_count` (RQ-XMODEL stays `blocked_rq_count: 1`) |
| 10 | `E16 … PREPARED / NOT AUTHORIZED / NOT EXECUTED … 0 calls` | README, `docs/experiment.md`, `context.md`, `docs/PACKAGE_MANIFEST.md`, `docs/review1_demo.md`, `docs/review1_evidence.md` | 2026-10-06 **17:27–17:43 IST**, i.e. **38–46 min before** execution at 18:21 IST | **stale current-status claims — must fix (Task 2b)** |
| 11 | `E16 BLOCKED`, `27 artifacts`, `1720 provider calls` | `results/final/final_research/*` | 2026-09-30 | **correct as a dated snapshot; do not rewrite.** Must be labelled as superseded rather than deleted |
| 12 | README test count `845`; dashboard `TEST_SUITE.passed = 910` | `README.md`, `content.py` L26 | stale | both stale — the suite actually reports **928** (2026-10-09 run). Fix from measured value only (Task 2 / Task 4) |

### 6.1 One sentence, true everywhere

> **E16 was authorized in §24 on 2026-10-06 (12:51:00 UTC) and executed as two arms: the
> `qwen1_5b` arm COMPLETED (48/99 calls, best 0.8333, mean-over-generations 0.7604); the
> `llama3_2` arm is INCOMPLETE (54/99 calls consumed, 51 successful, 3 non-retryable
> `TimeoutError` rejections, all 4 generations of partial fitness recorded, never wrote
> `result.json`). §25 recovery is PREPARED / NOT AUTHORIZED / NOT EXECUTED with 0 calls.
> Cross-model conclusions therefore remain unavailable.**

This is the wording Task 2 must converge the dashboard and current-status documents on.

---

## 7. What this pass did **not** do

* Did not edit or delete any `result.json`, `failure.json`, `config.json`, `state.json`,
  cache file, or any of the 24 `PROTECTED_ARTIFACTS`.
* Did not rewrite `docs/authorization.md` §23 (dated historical record) or §24/§25
  (already correct).
* Did not rewrite `results/final/final_research/*` (dated 2026-09-30 snapshot).
* Did not make a provider call, pull a model, open an authorization gate, rerun an
  experiment, or commit/push anything.

---

## 8. Machine-readable companion

See `01_e16_provenance_reconciliation.json` in this directory for the same table as data.
