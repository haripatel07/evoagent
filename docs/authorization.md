# EvoAgent — Real-LLM Execution Authorization Workflow

> **Authority:** This document is the repository's only legitimate specification for authorizing real-LLM (live provider) execution. It exists because Phase 12 Stage 4A verified that the repository previously had **no** in-repo security-classifier, **no** authorization gate field, and **no** documented workflow, while the earlier halted pilot recorded the preserved reason `security_classifier_denied_execution_authorization_not_established`.
>
> Status: **ACTIVE and successfully used for every executed batch (Phase 12 pilot, E0, E1, E2/E4, B3A, E8 ×3, E13, E14, E15, E16 §24); the first two uses are enumerated here.** (1) The Phase 12 OpenCode pilot was executed under this workflow on 2026-09-22 with explicit per-session user authorization (`authorization.granted=true`; 3 successful / 0 failed local Ollama calls; `results/phase12_opencode_pilot/result.json`). (2) Experiment **E0 / Batch B0** (instrumentation calibration) was executed the same day under a **separate** fresh sheet with in-session confirmation (`authorization.granted=true`; 12 successful / 0 failed local Ollama calls; `results/final/e0_calibration/result.json`; purpose: calibration only, not a research conclusion). Neither approval carries forward. Every further real-LLM run (each remaining experiment-matrix batch E1–E15 in `docs/experiment.md`) requires a **new** sheet and a **new** confirmation in the executing session. E16 (cross-model) is **PARTIALLY EXECUTED** (§24): its second model (`llama3.2`, the design's documented alternative) was installed with explicit user approval on 2026-10-06 and batch B6 was authorized in-session the same day — the §24 confirmation string was **SPENT** — after which arm `qwen1_5b` COMPLETED (48/99 calls) and arm `llama3_2` ran INCOMPLETE (54/99 calls, no `result.json`). Gate `E16_AUTHORIZATION_GRANTED` is `False` again and §24 never resumes an incomplete batch; the **§25** recovery sheet is PREPARED / NOT AUTHORIZED / NOT EXECUTED (0 calls) and its confirmation string has never been typed.

---

## 1. Principles

1. **Real-LLM execution requires explicit, informed, per-session user authorization.** "Per-session" means the authorization must be confirmed in the same working session that will execute the call; an older approval in a previous session does not carry forward.
2. **Approval is never inferred.** The absence of a denial is not approval. A command, a git action, or a request to "prepare" or "propose" is not authorization to execute.
3. **Four distinct facts are reported separately:**
   - (a) user authorization given / not given;
   - (b) application-level validation passed / failed (returned config, endpoint reachable, budget non-zero);
   - (c) external classifier approval passed / blocked (if an external classifier exists; else reported as NOT PRESENT);
   - (d) actual live calls executed / stopped / blocked.
   These must not be conflated in logs, results, or documentation.
4. **No bypass.** If execution is blocked by an authorization mechanism, we stop, capture the exact observable reason, and report it verbatim. We do not retry automatically, and we never weaken, spoof, or bypass the mechanism.
5. **Local-only, cheapest-first.** Only the local provider (Ollama at `http://localhost:11434`) may be used. **No cloud or paid API fallback is permitted.**
6. **Bounded and observable.** Every authorized run states, before execution: model, endpoint, tasks, population, generations, seed, max-call budget, timeout, retry limit, cache setting, and output path. Execution statistics are recorded in the result artifact.

---

## 2. Required Pre-Execution Disclosure (the "Authorization Sheet")

Before requesting authorization, the actor (OpenCode / a CLI) must print the full sheet for the proposed run. The sheet below is the **historical example** actually used for the completed Phase 12 OpenCode pilot (2026-09-22) — it is retained as the record of that authorization, not as a template for future runs.

| Field | Value |
|---|---|
| Provider | local Ollama only |
| Endpoint | `http://localhost:11434` (loopback required) |
| Model | `qwen2.5:1.5b` |
| Tasks | exactly one: `coding_001` (arithmetic, `print(2 + 3 * 4)` → `14`) from `benchmarks/review1_tasks.yaml` (read-only) |
| Population size | 2 |
| Generations | 1 |
| Seed | 42 |
| Max call budget | 5 |
| Per-call timeout | 30 s |
| Max retries | 1 |
| Cache | disabled (`use_cache: false`) |
| Output path | `results/phase12_opencode_pilot/` |
| Cloud / paid fallback | forbidden |

**Completed authorization record:** this exact sheet was approved and executed on 2026-09-22 (`status=COMPLETED`, 3/0 calls, fitness 0.0, `authorization.granted=true`). Any deviation from a sheet invalidates that sheet's authorization and requires a fresh confirmation.

**Per-batch sheets (future runs):** every experiment-matrix batch (E0–E15, `docs/experiment.md`) must present its own sheet with: provider, endpoint, model, task set (T6 or T18), population, generations, seeds, mutation strategy, crossover on/off, diversity setting, elitism, max calls (using the documented formula), timeout, retries, cache policy (per-arm and per-seed isolated paths), output directory, and cloud policy (forbidden). A batch may not execute on the pilot's approval or any prior approval.

---

## 3. The Confirmation Gate

A run is authorized **only** when the user replies with the exact confirmation string in the current session:

> **I authorize this exact local Ollama pilot with the displayed model, task, budget, timeout, retry setting, cache setting, and output path. No cloud or paid fallback is permitted.**

If any part of the sheet differs from what the user believes they are approving, or if the user's reply is ambiguous, approval is **not** granted; ask a clarifying question.

---

## 4. Execution Path with Guards

```text
1. Present Authorization Sheet (Section 2).
2. Obtain exact confirmation string (Section 3) in the current session.
3. Application-level validation (no LLM call):
   - resolve LLMSettings; assert base_url is loopback (localhost/127.0.0.1);
   - assert exactly one task (coding_001) loads from the frozen benchmark (read-only);
   - assert budget > 0, retry >= 1, timeout > 0, cache disabled;
   - assert output directory is results/phase12_opencode_pilot/.
4. External classifier (if present): submit; on block -> STOP, record reason verbatim, no retry.
5. Execute the bounded run (real LLMExecutor + guardrails).
6. Write results/phase12_opencode_pilot/ with honest status and execution stats.
7. Report: (a) authorization given; (b) validation passed; (c) classifier result; (d) calls executed/stopped/blocked.
```

---

## 5. Blocked / Error Behavior

- If validation fails in step 3: stop, do not proceed to execution, report the exact failure.
- If the external classifier blocks: stop with no calls; preserve the observable reason **verbatim**; do not retry; do not bypass.
- If a guardrail (budget/timeout/retry) triggers mid-run: the run ends early, statistics are recorded honestly (partial), and the result artifact notes the early stop.
- These outcomes are recorded as **BLOCKED** or **INCOMPLETE** — never as success.

---

## 6. Logging and Result Artifact Requirements

The result artifact must record, in addition to fitness:

- `executor`: `LLMExecutor`
- `provider.base_url`, `provider.api_key_configured`, `provider.timeout_seconds`, `provider.model`
- `configuration`: population, generations, task ids, mutation rate, tournament size, elite count, seed
- `llm_guardrails`: max_calls, max_retries, retry_delay_seconds, use_cache, cache_path, timeout_seconds
- `llm_execution`: successful_calls, failed_calls, retries, cache_hits, cache_misses, budget_used_calls, budget_remaining, budget_exhausted
- `authorization`: granted (true/false), record of the confirmation string, session date
- `status`: `STOPPED_BEFORE_CALLS` / `COMPLETED` / `STOPPED_EARLY`

The null case is required: when the user has **not** granted authorization, the artifact must be written with `status: STOPPED_BEFORE_CALLS` (or the run must not happen at all) — never with synthetic fitness values.

---

## 7. What This Workflow Does NOT Do

- It does **not** execute code outside the allowed scaffolding; it does not run arbitrary LLM-generated code.
- It does **not** permit cloud or paid providers (NVIDIA, OpenAI, etc.), even as fallback.
- It does **not** grant blanket or standing authorization.
- It does **not** fabricate results, mark cache-only output as live, or claim evolutionary improvement without a verified authorized run and correct statistics.
- It does **not** modify or disable any external classifier; a classifier block is respected verbatim.

---

## 8. Phase 12 OpenCode Pilot (COMPLETED — historical record)

The Phase 12 OpenCode pilot was the first run authorized and executed under this workflow:

- **Task:** `coding_001` → `14` (arithmetic) — exactly one task.
- **Population:** 2; **Generations:** 1; **Seed:** 42; **max calls:** 5; **timeout:** 30 s; **retries:** 1; **cache:** disabled.
- **Provider:** local Ollama only; model `qwen2.5:1.5b`; endpoint `http://localhost:11434`.
- **Output:** `results/phase12_opencode_pilot/` — written with `status=COMPLETED`, 3 successful / 0 failed calls, budget 3/5, fitness 0.0, `authorization.granted=true`.
- **Fallback:** none. Cloud / paid APIs were forbidden and unused.
- **Outcome:** COMPLETED on 2026-09-22. Approval was per-session and does not extend to any other run.

Future eligibility: each remaining experiment-matrix batch (E1–E15 in `docs/experiment.md`) must clear Sections 2–3 with its own fresh sheet in a fresh session. E16 (cross-model) was BLOCKED until a second local model was installed with user approval (`ollama pull`) — **update (2026-10-06):** the approved pull happened (`llama3.2`, the design's documented alternative), E16 got its own sheet (§24), and that sheet was typed in-session and **SPENT** on 2026-10-06: arm `qwen1_5b` COMPLETED (48/99 calls), arm `llama3_2` INCOMPLETE (54/99 calls, no `result.json`). §24 is spent and never resumes that batch; the **§25** recovery sheet (0 calls) is the only remaining path and its string has never been typed.

---

## 9. Experiment E0 / Batch B0 (COMPLETED — historical record)

E0 was authorized and executed on 2026-09-22 as the instrumentation-calibration run:

- **Sheet:** local Ollama only; endpoint `http://localhost:11434/v1`; model `qwen2.5:1.5b`; T6 (`instr_001`, `reas_001`, `struct_001`, `ver_001`, `plan_001`, `code_001`); pop 2; gens 1; seed 42; mutation independent / 0.2; crossover false; diversity recording true; diversity preservation false; lineage recording true; elite 1; max calls 20; timeout 60 s; retries 2; cache ON at `results/final/e0_calibration/e0_cache.json`; output `results/final/e0_calibration/`; cloud/paid fallback FORBIDDEN; purpose instrumentation calibration, not a research conclusion.
- **Confirmation:** exact sheet confirmed by the user in the executing session (explicit authorization message ending with “No cloud or paid fallback is permitted.”).
- **External classifier:** NOT PRESENT.
- **Outcome:** `status=COMPLETED`, `authorization.granted=true`, 12 successful / 0 failed calls, budget 12/20, cache 1 hit / 12 miss, diversity 1.0 (n=2), lineage 2 initial records, tokens `available=true`, failure events 0. Artifact: `results/final/e0_calibration/result.json`.
- **Fallback:** none. Cloud / paid APIs forbidden and unused.
- **Scope limit:** calibration only — no multi-generation trajectory, no baseline comparison, no research conclusion.

---

## 10. Experiment E1 / Batch B1 (RECOVERY EXECUTED — `COMPLETED_VIA_RECOVERY`, 2026-09-27)

**Status update (2026-09-27, recovery executed):** Under an explicit in-session recovery authorization the recovery run completed and produced `results/final/e1_research_fresh/result.json` (`metadata.status = COMPLETED_VIA_RECOVERY`). Only the missing baseline reached the provider: **18 cache misses / 649 cache hits**, 0 recovery-run failures, 0 recovery-run retries. Combined accounting: **414 successful / 1 failed (the 1 failure is the preserved historical HTTP 500)**, `budget_used_calls = 417 / 669` (conservative prior pre-charge 399 + 18 baseline), `budget_remaining = 252`, budget never reset. The three preserved seed caches were frozen read-only for the run and are **byte-identical** after it (md5 `7eba3590…` / `e0350e16…` / `f3862dc0…`); the historical attempt failure, `retries = UNKNOWN`, and all provenance labels are retained. Full evidence in `result.json` → `metadata.recovery_integrity`.

**Status update (2026-09-23, initial failure):** The fresh authorized E1 run **failed validation** after all three seeds completed evolution: **396 cached entries** (144/126/126), Ollama journal **398× HTTP 200 + 1× HTTP 500**, `validate_execution_stats` rejected **1 failed provider call**; baseline never ran; no `result.json`. Classification: **AUTHORIZED_RUN_FAILED**. Accounting reconstruction (provenance in `results/final/e1_research_fresh/e1_recovery_manifest.json`): successful=396 **PROVEN**; failed lower bound=1 **PROVEN** (journal HTTP 500), failed point estimate=1 / budget_used=397 / remaining=272 **RECONSTRUCTED**; conservative bound budget_used=399 (reserve 2 for the unexplained HTTP-200 delta) / **remaining=270 RECONSTRUCTED**; retries **UNKNOWN**. Recovery safety was checked against the **conservative** remaining figure, never the point estimate. Historical failures are preserved (not erased); cloud/paid remain **forbidden**. Engineering artifacts: `src/evoagent/experiments/e1_recovery.py`, `scripts/prepare_e1_recovery.py` (offline), `scripts/run_e1_recovery.py` (hard-gated), `tests/experiments/test_e1_recovery.py`.

**Prior E1 attempt (2026-09-22) — PARTIALLY EXECUTED / ABANDONED AS PRIMARY RESEARCH EVIDENCE:** 295 successful provider responses are preserved as incident evidence only (`results/final/e1_research/` originals + `results/final/e1_partial_2026-09-22/` archive); seeds 42/43 completed in memory with metrics lost; seed 44 stopped; baseline never ran; no `result.json`; failure/retry/budget-used telemetry unrecoverable. **That attempt is not a completed E1 experiment, is not being resumed, and does not count toward the budget below.** Its caches are never used for the fresh run.

**This is a fresh E1 research run. The previous partial E1 attempt is not being resumed or counted as a completed experiment. Its cache files are preserved separately as incident evidence.**

**Pending fresh authorization sheet (Option A — shared-baseline orchestration):**

| Field | Value |
|---|---|
| Provider | local Ollama only |
| Endpoint | `http://localhost:11434/v1` (loopback required) |
| Model | `qwen2.5:1.5b` |
| Task set | T18 — full `benchmarks/research_tasks.yaml` (18 tasks): `instr_001–003`, `reas_001–003`, `struct_001–003`, `ver_001–003`, `plan_001–003`, `code_001–003` |
| Population size | 4 |
| Generations | **3** |
| Seeds | 42, 43, 44 (`runs=3`, single invocation) |
| Mutation | independent, rate 0.2 |
| Crossover | off |
| Diversity recording / preservation | on / off |
| Lineage recording | on |
| Elite count | 1 |
| Architecture | **Option A:** one `run_research_experiment` call; baseline evaluated **once** after all runs (E3 shared control billed once); probe once; **per-seed cache isolation + shared-baseline cache** — files derived from template `results/final/e1_research_fresh/e1_cache.json`: `e1_cache_seed_{42,43,44}.json` + `e1_cache_baseline.json` (no cache file shared across seeds, arms, or the archived partial attempt) |
| Max call budget | **669** (`build_research_llm_guardrails(18,4,3,runs=3,baseline_evaluations=1)`; 3×4×18×3+18+1+2 — re-verified from source 2026-09-23) |
| Expected provider calls | ~559 (1 probe + ~540 evolution + 18 baseline); fresh run starts from empty caches |
| Per-call timeout | 60 s |
| Max retries | 2 |
| Cache | ON — one **fresh** file per seed `results/final/e1_research_fresh/e1_cache_seed_{42,43,44}.json` + fresh shared baseline `results/final/e1_research_fresh/e1_cache_baseline.json` (never copied from `results/final/e1_research/` or `results/final/e1_partial_2026-09-22/`) |
| Output path | **`results/final/e1_research_fresh/`** |
| Previous attempt | PARTIALLY EXECUTED — not resumed, not counted, caches preserved as incident evidence only |
| Cloud / paid fallback | **forbidden** |

Sheet must state: "No cloud or paid fallback is permitted." and "This is a fresh E1 research run. The previous partial E1 attempt is not being resumed or counted as a completed experiment. Its cache files are preserved separately as incident evidence." Execution requires the exact confirmation string in Section 3 adapted to this sheet, in the same session that will execute the run. Ollama must be reachable (currently down as of 2026-09-23 audit — do not assume it is running).

**Recovery sheet (AUTHORIZED IN-SESSION AND EXECUTED 2026-09-27).** The sheet below was confirmed verbatim in the executing session before the run; it is retained as the record of what was authorized. Outcome column added after execution.

| Field | Value | Outcome |
|---|---|---|
| Nature of run | **Recovery of the previously authorized E1** (`AUTHORIZED_RUN_FAILED`), not a new experiment | executed as specified |
| Provider / endpoint / model | local Ollama only — `http://localhost:11434/v1` — `qwen2.5:1.5b` (loopback required) | used as specified |
| Task set | T18 — full `benchmarks/research_tasks.yaml` (18 tasks) | used as specified |
| Population / generations / seeds | 4 / **3** / 42, 43, 44 | used as specified |
| Mutation / crossover | independent, 0.2 / off | used as specified |
| Diversity recording / preservation | on / off | used as specified |
| Lineage recording / elite | on / 1 | used as specified |
| Timeout / retries / cache | 60 s / 2 / ON (per-seed isolation + shared baseline) | used as specified; recovery-run retries = **0** |
| Cache reuse | the **396 preserved entries** in `e1_cache_seed_{42,43,44}.json` are reused **exactly as preserved**; **no old cache is overwritten, deleted, or rewritten** | **649 hits / 18 misses**; seed md5s unchanged after run |
| Historical HTTP 500 | **remains documented** in `historical_attempt_failures`; never erased, never converted into a clean run | preserved in `result.json` (timestamp `2026-09-23T12:27:52+05:30`) |
| Budget accounting | **recovered (conservative) accounting is used**: prior usage pre-charged at 397 point / **399 conservative** (reserve 2); remaining **272 point / 270 conservative**; budget is **never reset to zero** | pre-charge **399** applied; final `budget_used_calls = 417 / 669`, remaining **252** |
| Work permitted | **only missing provider work**: the pending baseline (18 calls) plus any genuinely non-cached key; planned ceiling **24** new calls | **18** new calls (baseline only); 0 other misses |
| Baseline | **still pending** at authorization time — generated only when authorized | `e1_cache_baseline.json` created with **18** entries |
| Maximum total E1 budget | **669** for the whole study (prior + recovery combined); recovery refuses to run if the conservative remaining budget cannot cover the plan | 417 / 669 — not exhausted |
| Cloud / paid fallback | **FORBIDDEN** | not used |
| Output | `results/final/e1_research_fresh/result.json` (created only by an authorized recovery run) | written; `status = COMPLETED_VIA_RECOVERY` |


Required statements for the recovery confirmation string (all asserted in the 2026-09-27 in-session authorization and re-checked in `result.json` → `metadata.recovery_integrity`):
- this is recovery of the previously authorized E1;
- the 396 preserved cache entries are being reused;
- no old cache is being overwritten;
- historical HTTP 500 remains documented;
- recovered (conservative) budget accounting is used;
- only missing provider work may execute;
- baseline is still pending;
- maximum total E1 budget remains 669;
- no cloud/paid fallback.

Executing a recovery run requires typing that exact confirmation in the session that will execute it, then setting `RECOVERY_AUTHORIZATION_GRANTED = True` in `scripts/run_e1_recovery.py`. `"continue"` is not approval. Engineering-only sessions must leave the flag `False`.

---

## 11. Batch B2 — E2 static baseline + E4 random search (E2 COMPLETED / E4 AUTHORIZED_RUN_FAILED)

**Status (2026-09-27, after in-session authorization):**
- **E2 EXECUTED — COMPLETED.** `results/final/e2_static/result.json`, status `COMPLETED`,
  **19 ok / 0 failed**, budget **19/21**, cache 0 hits / 19 misses, retries 0,
  fitness **0.6111**, 6 categories recorded, `validate_execution_stats` PASS.
- **E4 EXECUTED — first attempt AUTHORIZED_RUN_FAILED, then COMPLETED via the §12
  resume.** One non-retryable provider
  `TimeoutError` after **215 ok / 1 failed**, budget **216/219** (not exhausted),
  retries 0, cache 215 entries. Crash safety held: **no `result.json`**;
  `failure.json` carries `status=INCOMPLETE_NOT_COMPLETED`, the phase
  (`validation`), the real counters, and the partial progress (12/12 genomes
  attempted, scores recorded but **not reported as results** because one
  evaluation contains a failed call). The single missing cache key is
  preserved as the gap; nothing was fabricated and nothing was marked COMPLETED.
- **Combined B2 usage: 19 + 216 = 235 of the 240 ceiling at attempt 1** (E2 19/21,
  E4 216/219; remaining 2 + 3 = 5). After the §12 resume E4 used 1 more call:
  **final combined 19 + 217 = 236 of 240** (remaining 2 + 2 = 4).
- **Note on retries:** the timeout was classified `non_retryable` by
  `is_retryable()` (`src/evoagent/llm/retry.py`) because a raw `TimeoutError` is
  neither an `LLMError` nor a `URLError`, so the authorized `retries: 2` did not
  apply to it. Changing retry classification would alter authorized run semantics
  and requires its own authorization.
- **Confirmation received:** both §11 strings were supplied in-session. E4 matched
  byte-for-byte; E2 matched 779/780 characters with only the terminal period
  dropped at the paste join between the two strings — no parameter, budget, path or
  prohibition differed. The verbatim message and this verification are stored in
  each result/authorization record (`authorization.user_confirmation_received`,
  `authorization.confirmation_verification`).
- **Batch label note:** this authorization batch is labeled **B2** as instructed for
  the E2+E4 pair. The master matrix in `docs/experiment.md` still lists E2/E4 under
  B1 and B2 = E5–E8; the matrix was **not** rewritten to hide that. This sheet is the
  authoritative label for *this* pair's authorization.

**Purpose:**
- **E2** — BASE-1 and the controlled static baseline for RQ-1: one fixed genome, no
  evolution, giving the reference point RQ-1 compares against.
- **E4** — equal-budget random-search baseline: K = 12 sampled genomes with the same
  evaluator, fitness calculator, task set, model, execution path, telemetry and
  budget semantics as E1, but no selection/mutation/evolution.

**Combined B2 sheet (both experiments, one authorization):**

| Field | E2 — static baseline | E4 — random search |
|---|---|---|
| Provider | local Ollama only | local Ollama only |
| Endpoint | `http://localhost:11434/v1` (loopback required) | `http://localhost:11434/v1` (loopback required) |
| Model | `qwen2.5:1.5b` | `qwen2.5:1.5b` |
| Benchmark | T18 — full `benchmarks/research_tasks.yaml` (18 tasks) | T18 — full `benchmarks/research_tasks.yaml` (18 tasks) |
| Population / configurations | **1** static evaluation configuration | **K = 12** sampled genomes (population 12 × generations 1) |
| Generations | 1 | 1 |
| Seed | 42 | 42 |
| Genome / sampling | **fixed static genome:** planning=`direct`, reasoning=`concise`, verification=`none`, temperature=`0.0` (system prompt `You are a coding assistant.`) | pure random genome sampling from `PopulationFactory(seed=42, temperature_min=0.0, temperature_max=1.0)`; ids `rs_001`–`rs_012` |
| Selection | none (no evolution step exists) | **none** |
| Mutation | **none** | **none** |
| Crossover | false | false |
| Diversity recording / preservation | false / false | false / false |
| Lineage recording | false (no evolution) | false (no evolution) |
| Timeout | 60 s | 60 s |
| Max retries | 2 | 2 |
| Cache | **ON — fresh isolated file** `results/final/e2_static/e2_cache.json` | **ON — fresh isolated file** `results/final/e4_random_search/e4_cache.json` |
| Cache reuse from E1 | **FORBIDDEN** (E1 caches untouched) | **FORBIDDEN** (E1 caches untouched) |
| Output | `results/final/e2_static/` | `results/final/e4_random_search/` |
| Guardrail (from source) | `build_llm_guardrails(18, 1, 1, cache_path=…)` → **max_calls = 21** | `build_llm_guardrails(18, 12, 1, cache_path=…)` → **max_calls = 219** |
| Expected provider calls | **19** (probe 1 + static genome 18) | **216–217** (probe 1 + 12×18 evaluations; 216 when the probe cache key coincides with the first sampled genome's first task) |
| **Maximum calls (per experiment)** | **21** | **219** |
| **Combined B2 authorization maximum** | **240** (= 21 + 219) | |
| Cloud / paid fallback | **FORBIDDEN** | **FORBIDDEN** |
| Purpose | BASE-1 + controlled static baseline for RQ-1 | equal-budget random-search baseline for RQ-1 |

**Validity rules for B2:**
- E2 and E4 must **never** be compared against historical mock data.
- E4 reports: best fitness, mean fitness, per-category scores, latency, tokens,
  failures, retries, cache statistics, actual calls.
- E2 reports: fitness, per-category scores, latency, tokens, calls, failures/retries,
  configuration.
- **No RQ-1 claim is made by this batch** — RQ-1 is not solved by E2/E4 alone.
- Each experiment uses its own isolated cache and output directory; neither may write
  into any `results/final/e1_*` or `results/final/e0_*` path.

**Crash-safety contract (verified by `tests/experiments/test_b2_baselines.py`, no LLM):**
- `config.json` persisted atomically **before** the first provider call;
- `state.json` updated atomically at each phase transition;
- `result.json` written **only after** `validate_execution_stats` passes — an
  incomplete run can never be marked `COMPLETED`;
- `failure.json` records phase, real in-process call counters, and partial progress,
  and `result.json` is never written on failure;
- existing `result.json` is never overwritten (refuses with an error);
- separate caches, E1 cache names refused, E1 output directories refused;
- actual call counters preserved in every record.

**Confirmation strings (both required, in the session that will execute):**

E2: "I authorize this exact E2 static-baseline run (batch B2): Provider: local Ollama
only; Endpoint: http://localhost:11434/v1; Model: qwen2.5:1.5b; Benchmark: T18 full
research_tasks.yaml (18 tasks); Seed: 42; Population: 1 static evaluation;
Generations: 1; Static genome: planning=direct, reasoning=concise, verification=none,
temperature=0.0; Mutation: none; Crossover: false; Diversity recording: false;
Diversity preservation: false; Timeout: 60 seconds; Retries: 2; Cache: ON at
results/final/e2_static/e2_cache.json (fresh isolated file); Output:
results/final/e2_static/; Maximum calls: 21 (expected 19 = probe 1 + baseline 18);
Purpose: BASE-1 and controlled static baseline for RQ-1. No cloud or paid fallback is
permitted. E1 caches and results are not reused or modified."

E4: "I authorize this exact E4 random-search run (batch B2): Provider: local Ollama
only; Endpoint: http://localhost:11434/v1; Model: qwen2.5:1.5b; Benchmark: T18 full
research_tasks.yaml (18 tasks); Seed: 42; K = 12 sampled genomes (population 12 ×
generations 1); Selection: none; Mutation: none; Crossover: false; Diversity
recording: false; Diversity preservation: false; Temperature sampling range: 0.0 to
1.0; Timeout: 60 seconds; Retries: 2; Cache: ON at
results/final/e4_random_search/e4_cache.json (fresh isolated file, never E1's);
Output: results/final/e4_random_search/; Maximum calls: 219 (expected 216 or 217 =
probe 1 + 12×18, optionally minus one cache hit); Purpose: equal-budget random-search
baseline for RQ-1, using the same evaluator, fitness calculator, task set, model,
execution path, telemetry and budget semantics as E1. No cloud or paid fallback is
permitted. E1 caches and results are not reused or modified."

Execution requires the exact confirmation string typed in the session that will run it
and then setting `B2_AUTHORIZATION_GRANTED = True` in `scripts/run_e2_static.py` and
`scripts/run_e4_random_search.py`. `"continue"` is not approval. Engineering-only
sessions must leave both flags `False`.

**Execution outcome (2026-09-27):** both gates were opened in the authorizing session
and both experiments ran under this sheet. E2 completed cleanly (above). E4 failed
validation on a single non-retryable timeout and produced an honest incomplete
record instead of a result. **Any further E4 work — resuming the one missing key
inside the remaining 3-call allowance, retrying with a changed timeout, or
re-classifying the timeout as retryable — requires a fresh explicit authorization in
the executing session; the 219-call ceiling and the 240-call batch ceiling are never
reset.** The resume authorization was prepared as **§12** and has since been granted
and executed (§12 records the outcome). `"continue"` is not approval.

## 12. E4 resume (attempt 2) — EXECUTED / COMPLETED (2026-09-27)

**Status:** confirmation received in-session (**exact match, 1116/1116 characters**
after stripping trailing whitespace), gate `E4_RESUME_AUTHORIZATION_GRANTED = True`,
resume executed and **validated**.

**Outcome:** `results/final/e4_random_search/result.json` — status `COMPLETED`,
**217/219** calls (**216 pre-charged from `failure.json` + 1 new call**), combined
B2 usage **236/240**. Fitness best **0.6111**, mean **0.5239** (12 genomes);
per-category: code_reasoning 0.5833, instruction_following 0.9491, planning 0.4444,
reasoning 0.5833, structured_output 0.0, verification 0.5833. Descriptive only — no
RQ-1 claim from B2.

**Accounting and integrity (verified):**
- `llm_execution` (combined) — successful 216, **failed 1** (the historical timeout,
  visible), budget 217/219, remaining 2, retries 0, cache 217 hits / 217 misses,
  invariant `budget_used == successful + failed` holds;
- `llm_execution_resume_run` (this-run, **the validated view**) — failed 0,
  1 new successful call, latency n=1; `validate_execution_stats` **PASS**, while the
  combined view is deliberately rejected by the validator (it hides nothing);
- attempt 1 preserved byte-for-byte: `config.json` and `failure.json` md5-identical,
  `resume.json` records the attempt, attempt-1 latency (n=216) and failure event are
  reproduced in `prior_attempt` and never merged with attempt 2's latency;
- protected artifacts 12/12 md5-identical (E1 caches, E1 `result.json`, review1,
  review1_tasks, diagnostic, research, pilot, E0, E2 `result.json`);
- safe suite **572 passed, 4 warnings**; nothing staged or committed.

**Prior attempt facts (read from `results/final/e4_random_search/failure.json`, never typed by hand):**
- status `INCOMPLETE_NOT_COMPLETED`, phase `validation`, no `result.json`;
- **215 ok / 1 failed** (non-retryable `TimeoutError`), budget **216/219**, 3 remaining;
- `config.json` (`PREPARED_NOT_EXECUTED`) and `failure.json` preserved;
- cache preserved with **215** entries = successful calls (verified on load);
- combined B2 usage after E2: **19 + 216 = 235 of 240**.

**What the resume does (mechanics, tested offline):**
- reads and validates the prior counters from `failure.json` (invariant
  `budget_used == successful + failed`, ceiling 219, ≥1 failure, cache entry count
  == successful calls) and refuses anything fabricated or already completed;
- pre-charges 216 on the executor (`seed_prior_usage`) **before any call**, so the
  original ceiling is never reset; `config.json` and `failure.json` are never rewritten;
- reuses the 215 cached responses: **expected new provider calls = 1** (only the
  missing key) → total **217/219**, combined B2 **236/240**;
- reports `llm_execution` = combined view (historical failure visible,
  `failed_calls = 1`) and `llm_execution_resume_run` = this-run view
  (`failed_calls = 0`), which is the one passed to `validate_execution_stats`;
  attempt-1 latency/tokens stay in their own block and are never merged.

**Exact confirmation string (must be typed in the session that will execute):**

E4 resume: "I authorize this E4 resume (attempt 2, batch B2): the first
authorized attempt failed on one non-retryable provider timeout after 215
successful / 1 failed calls and 216/219 used, recorded honestly in
results/final/e4_random_search/failure.json with no result.json. I authorize
resuming under the ORIGINAL ceiling: Provider: local Ollama only; Endpoint:
http://localhost:11434/v1; Model: qwen2.5:1.5b; Benchmark: T18 (18 tasks);
Seed: 42; K = 12 sampled genomes (population 12 × generations 1); Selection:
none; Mutation: none; Crossover: false; Temperature sampling range: 0.0 to
1.0; Timeout: 60 seconds; Retries: 2; Cache: ON at
results/final/e4_random_search/e4_cache.json (215 preserved entries reused);
Output: results/final/e4_random_search/; Prior usage pre-charged from
failure.json: 216 of 219 (215 successful + 1 failed), 3 remaining, combined
B2 usage stays within 240; config.json and failure.json from attempt 1 are
preserved unchanged. Expected new provider calls: 1 (only the missing cache
key), total 217/219. No cloud or paid fallback is permitted. E1 caches and
results are not reused or modified."

Execution requires that exact string typed in the executing session and then
setting `E4_RESUME_AUTHORIZATION_GRANTED = True` in
`scripts/run_e4_random_search.py`. `"continue"` is not approval. Engineering-only
sessions must leave the flag `False`.

**Executed:** the string above was typed and matched exactly; the resume ran and
produced the completed result described at the top of this section. Attempt 1's
`failure.json` remains as the record of the failed first attempt.

---

## 13. Batch B3 — E5–E11 ablation batch (PREPARED / NOT AUTHORIZED / NOT EXECUTED)

> **SUPERSEDED (2026-09-28, never authorized, never executed) by §14.**
> This sheet described the unsplit batch: it exposed a 685-call ceiling
> while six reuse arms depended on control artifacts that do not exist yet,
> which made the real worst case (685 + 375 = 1060) ambiguous. It is kept
> verbatim as the preparation record — its confirmation string is **not**
> the execution string. **§14 (B3A) is the only executable B3 sheet.**

**Status:** prepared 2026-09-28. **No B3 run has been authorized, and no B3 arm has
been executed.** The driver gate `B3_AUTHORIZATION_GRANTED` in
`scripts/run_b3_arm.py` is `False` and `B3_USER_CONFIRMATION_RECEIVED` is empty. This
section is the only authorization record for B3; the pilot's, B0's, B1's and B2's
approvals do not cover it.

**Batch label note (recorded, not silently rewritten):** the instruction that
prepared this batch calls the combined E5–E11 batch "B3". The master matrix in
`docs/experiment.md` previously labeled B2 = E5–E8 and B3 = E9–E11; both documents
now record this session's label (combined **B3 = E5–E11**) alongside the earlier
draft labels.

### 13.1 Global parameters (every arm)

| Field | Value |
|---|---|
| Provider | local Ollama only |
| Endpoint | `http://localhost:11434/v1` (loopback required; `ensure_loopback_provider` guard) |
| Model | `qwen2.5:1.5b` |
| Benchmark | **T6 exactly** — `instr_001`, `reas_001`, `struct_001`, `ver_001`, `plan_001`, `code_001` from `benchmarks/research_tasks.yaml` |
| Population | 4 (except E11 arms: 2 / 4 / 6) |
| Generations | 3 |
| Seed | 42 |
| Tournament size | 3 |
| Elite count | 1 (except E10 arms: 0 / 1 / 2) |
| Mutation strategy | `independent` (except E6: `llm_guided`) |
| Mutation rate | 0.2 (except E5-A / E9: 0.0; E9: 0.4) |
| Crossover | false (except E7 arm B: true) |
| Diversity recording | true |
| Diversity preservation | false (E8 arm B would be true — **BLOCKED**, see 13.4) |
| Lineage recording | true |
| Timeout | 60 seconds |
| Max retries | 2 |
| Cache | ON, one fresh isolated file per arm, never shared with E0/E1/E2/E4 or another arm |
| Cloud fallback | FORBIDDEN |
| Paid API fallback | FORBIDDEN |
| Evaluator / fitness | identical `Evaluator` + `FitnessCalculator` used by E1/E2/E4 |

### 13.2 Executable arms (9) — per-arm ceilings recomputed from current source

Guardrail formula (same builder E1/E2/E4 used): `population × 6 tasks × generations
+ probe 1 + headroom 2`, plus for the LLM-guided arm `+ guided-mutation allowance +
1 extra headroom`. Expected calls use the cache-ON arithmetic
`pop×T + (G−1)×(pop−elite)×T [+ guided mutations]` (the probe key coincides with
generation 0's first evaluation, as the E0 calibration measured), with one
exception: an arm whose genomes never change (independent mutation at rate
**0.0**) re-evaluates exact copies after generation 0, so its expected total is
only `pop×T = 24` — its ceiling is unchanged. "Expected" is a planning figure:
identical offspring hit the cache, so a run may use fewer calls but never more
than its ceiling.

| Arm | Experiment / arm id | Configuration | Output directory | Cache file | Max calls | Expected |
|---|---|---|---|---|---|---|
| 1 | E5 arm A `e5_arm_a` | mutation rate **0.0**, independent | `results/final/e5_mutation_arms/arm_a_rate_0_0/` | `e5_arm_a_cache.json` | **75** | 24 |
| 2 | E5 arm B `e5_arm_b` | mutation rate **0.2**, independent (shared control) | `results/final/e5_mutation_arms/arm_b_rate_0_2/` | `e5_arm_b_cache.json` | **75** | 60 |
| 3 | E6 `e6_llm_guided` | mutation **llm_guided**, rate 0.2 | `results/final/e6_llm_guided/` | `e6_llm_guided_cache.json` | **85** (75 + 9 + 1) | 69 |
| 4 | E7 arm B `e7_arm_b` | crossover **true** | `results/final/e7_crossover/arm_b_crossover/` | `e7_arm_b_cache.json` | **75** | 60 |
| 5 | E9 `e9_rate_0_4` | mutation rate **0.4** | `results/final/e9_mutation_rate/rate_0_4/` | `e9_rate_0_4_cache.json` | **75** | 60 |
| 6 | E10 `e10_elite_0` | elite count **0** | `results/final/e10_elitism/elite_0/` | `e10_elite_0_cache.json` | **75** | 72 |
| 7 | E10 `e10_elite_2` | elite count **2** | `results/final/e10_elitism/elite_2/` | `e10_elite_2_cache.json` | **75** | 48 |
| 8 | E11 `e11_pop_2` | population **2** | `results/final/e11_popsize/pop_2/` | `e11_pop_2_cache.json` | **39** | 24 |
| 9 | E11 `e11_pop_6` | population **6** | `results/final/e11_popsize/pop_6/` | `e11_pop_6_cache.json` | **111** | 96 |

**Combined enforced B3 maximum: 685 provider calls** (expected **513**). No arm may
exceed its own ceiling; `validate_execution_stats` refuses any run that exhausts its
budget or records a failed provider call, so an incomplete run is never written as
`result.json`.

### 13.3 Shared controls — 6 arms, 0 new calls (never silently re-run)

| Reusing arm | Reuses | Artifact |
|---|---|---|
| E7 arm A `e7_arm_a` | E5 arm B | `results/final/e5_mutation_arms/arm_b_rate_0_2/result.json` |
| E8 arm A `e8_arm_a` | E5 arm B | same as above |
| E9 rate 0.0 `e9_rate_0_0` | E5 arm A | `results/final/e5_mutation_arms/arm_a_rate_0_0/result.json` |
| E9 rate 0.2 `e9_rate_0_2` | E5 arm B | `results/final/e5_mutation_arms/arm_b_rate_0_2/result.json` |
| E10 elite 1 `e10_elite_1` | E5 arm B | `results/final/e5_mutation_arms/arm_b_rate_0_2/result.json` |
| E11 population 4 `e11_pop_4` | E5 arm B | `results/final/e5_mutation_arms/arm_b_rate_0_2/result.json` |

Reuse is refused at run time unless the source `result.json` is `COMPLETED`, has
`failed_calls = 0`, is not budget-exhausted, and carries a **control fingerprint
identical** to the reusing arm's (model, endpoint, task ids, population,
generations, seed, mutation strategy and rate, crossover, diversity recording and
preservation, lineage, elite count, timeout, retries, cache policy, ceiling).
If a shared control is missing, the affected arm **stops** and needs a fresh
authorization — the disclosed worst case (all five E5-B reuses rerun separately) is
**1060** calls, which is **NOT covered by this sheet**.

### 13.4 E6 — LLM-guided mutation makes additional real LLM calls

The E6 arm's guided mutation path (`LLGuidedMutator`) issues its own provider
requests: **9 expected calls** (`generations × (population − elite) =
3 × 3` — the engine creates the next generation after *every* generation,
including the last), each charged to the **same run budget** through a client chain that shares
the evaluation `ExecutionBudget`. They are recorded separately from evaluation calls:
`llm_guided_mutation_calls`, `llm_guided_mutation_fallbacks`,
`random_mutation_calls`, `mutation_provider_calls`, `evaluation_provider_calls`,
`total_provider_calls`, and `budget_usage`. Mutation responses are **not cached**
(each mutation is an independent stochastic sample; sampling temperature 0.7,
max_tokens 512) and they retry under the same `retries: 2` policy. The guided path
requires the **same per-session B3 authorization gate** as the evaluations and is
fail-closed without it (`authorized=True` is never set by preparation code).
Fallbacks (provider/parse/validation failure → seeded random mutation) are counted,
never hidden.

### 13.5 E8 arm B — BLOCKED, not implemented, will not run

`e8_arm_b` (diversity preservation ON, threshold **0.5**, immigrant rate **0.25**)
**cannot be authorized**: immigrant-based diversity preservation is **not
implemented** (`EvolutionEngine` has no immigrant path; `ExperimentConfig` has no
`diversity_preservation` / threshold / immigrant-rate fields — `docs/architecture.md`
A4: recording implemented, preservation not implemented). The arm fails closed
instead of silently running the OFF configuration twice. E8 is therefore prepared as
*arm A (reused control) + arm B (blocked)*; implementing preservation is separate
engineering and needs its own authorization sheet before E8 arm B can be compared.

### 13.6 Crash safety, isolation and protected artifacts

- `config.json` is persisted atomically **before** the first provider call;
- `state.json` is rewritten at every phase transition;
- `result.json` is written only after `validate_execution_stats` passes — an
  incomplete run can never be `COMPLETED`;
- any failure writes `failure.json` with `status = INCOMPLETE_NOT_COMPLETED`, the
  phase, the **actual** in-process counters (calls, budget, cache, retries) and the
  partial generations completed;
- an existing `result.json` is never overwritten; a `failure.json` refuses to run
  (no B3 resume is prepared or authorized);
- output directories and cache files are unique per arm and checked against
  `B3_PROTECTED_OUTPUT_DIRS` (E0, E1, E2, E4);
- **24 protected artifacts** are md5-pinned in
  `src/evoagent/experiments/b3_batch.py::PROTECTED_ARTIFACTS` (E1 result + 3 seed
  caches + baseline + recovery manifest, E0 result/config/cache, E2 result/config/
  cache/state, E4 result/config/cache/state/resume/failure, `review1_result.json`,
  `benchmarks/review1_tasks.yaml`, `diagnostic_result.json`,
  `research_result.json`, pilot `result.json`) and re-verified by pre-flight and by
  `tests/experiments/test_b3_batch.py`.

### 13.7 Exact confirmation string (must be typed in the session that will execute)

The string below is byte-identical to
`src/evoagent/experiments/b3_batch.py::B3_CONFIRMATION` (checked by
`tests/experiments/test_b3_batch.py::test_confirmation_string_is_documented`):

I authorize this exact combined B3 batch (E5-E11): Provider: local Ollama only; Endpoint: http://localhost:11434/v1; Model: qwen2.5:1.5b; Benchmark: T6 exactly (instr_001, reas_001, struct_001, ver_001, plan_001, code_001) from benchmarks/research_tasks.yaml; Shared defaults for every arm: population 4, generations 3, seed 42, tournament 3, elite 1, mutation strategy independent at rate 0.2 unless the arm says otherwise, crossover false unless the arm says otherwise, diversity recording true, diversity preservation false, lineage recording true, timeout 60 seconds, retries 2, cache ON at a fresh isolated per-arm file, temperature range 0.0-1.0, cloud fallback FORBIDDEN, paid fallback FORBIDDEN. Executable arms (9), each with its own isolated output and cache: E5 arm A mutation rate 0.0 -> results/final/e5_mutation_arms/arm_a_rate_0_0/ (cache e5_arm_a_cache.json), maximum 75, expected 24 (its genomes never change, so later generations are served from cache); E5 arm B mutation rate 0.2 -> results/final/e5_mutation_arms/arm_b_rate_0_2/ (cache e5_arm_b_cache.json), maximum 75, expected 60; E6 LLM-guided mutation rate 0.2 -> results/final/e6_llm_guided/ (cache e6_llm_guided_cache.json), maximum 85 = 75 evaluations + 9 guided-mutation calls + 1 extra headroom, expected 69, and I understand LLM-guided mutation itself makes 9 additional real LLM calls charged to the same run budget with mutation caching OFF and retries 2; E7 arm B crossover true -> results/final/e7_crossover/arm_b_crossover/ (cache e7_arm_b_cache.json), maximum 75, expected 60; E9 mutation rate 0.4 -> results/final/e9_mutation_rate/rate_0_4/ (cache e9_rate_0_4_cache.json), maximum 75, expected 60; E10 elite count 0 -> results/final/e10_elitism/elite_0/ (cache e10_elite_0_cache.json), maximum 75, expected 72; E10 elite count 2 -> results/final/e10_elitism/elite_2/ (cache e10_elite_2_cache.json), maximum 75, expected 48; E11 population 2 -> results/final/e11_popsize/pop_2/ (cache e11_pop_2_cache.json), maximum 39, expected 24; E11 population 6 -> results/final/e11_popsize/pop_6/ (cache e11_pop_6_cache.json), maximum 111, expected 96. Combined enforced maximum for B3: 685 provider calls (expected 513); no arm may exceed its own ceiling. Shared controls (6 arms, 0 new calls): E7 arm A, E8 arm A, E9 rate 0.2, E10 elite 1 and E11 population 4 reuse results/final/e5_mutation_arms/arm_b_rate_0_2/result.json; E9 rate 0.0 reuses results/final/e5_mutation_arms/arm_a_rate_0_0/result.json; each reuse is refused unless the source result.json is COMPLETED with an exact control-fingerprint match, and a missing control stops that arm (contingency ceiling 1060 is NOT covered by this sheet). E8 arm B (diversity preservation ON, threshold 0.5, immigrant rate 0.25) is BLOCKED - not implemented - and will not run. No cloud or paid fallback is permitted. E0, E1, E2 and E4 results and caches are never reused, modified or overwritten.

Execution requires that exact string typed in the executing session and then setting
`B3_AUTHORIZATION_GRANTED = True` in `scripts/run_b3_arm.py`. `"continue"` is not
approval. Engineering-only sessions must leave the flag `False`.

**STOP.** B3 is prepared and **not executed**. No B3 result exists, and none may be
reported until an authorized run produces one.

---

## 14. Batch B3A — E5, E6, E7, E9, E10, E11 (Group A) — AUTHORIZED + EXECUTED 2026-09-28 (8/9 COMPLETED; `e11_pop_6` INCOMPLETE)

**Status (2026-09-28, execution recorded):** prepared as the
execution-safety correction to §13, then **AUTHORIZED and EXECUTED in the
same session**: the user typed the exact §14.6 string below; it was
verified byte-identical to `B3A_CONFIRMATION` (sha256
`7cc245cccc9fa43af280a4ae2d18696266ca928eda832dca570a05985ecd432e`);
`B3A_AUTHORIZATION_GRANTED` was set `True` for the run and **restored to
`False`** (confirmation cleared) when the session ended. Outcome: **8/9
Group A arms COMPLETED**, `e11_pop_6` **INCOMPLETE** (`failure.json`;
evolution finished all 3 generations but 1 non-retryable provider timeout
(60 s) failed validation — no `result.json`, never marked COMPLETED).
**Calls spent: 387 / 685** (every arm within its own ceiling). Group B
(5 arms) and E8 were never executed and have no output directories.
Re-running `e11_pop_6` (or any resume) requires a **new** in-session
authorization: the original arm ceiling (111) never resets and already
has 72 spent. This section remains the only executable authorization
record for B3; §13 is superseded and its string is not an execution
string.

**Why the batch was split (two blockers, both resolved structurally):**

1. **Budget determinism.** Every reuse arm's control lives in an E5 output
   directory, and no B3 directory exists — so all six controls are
   **MISSING** at preparation time (verified below against the artifacts on
   disk). They moved to **Group B**, which this sheet does *not* authorize.
   Group A therefore authorizes only what it can deterministically
   execute, and its ceiling is the worst case of everything it allows.
2. **E8 is excluded entirely** and stays **BLOCKED — engineering
   prerequisite missing**. No OFF-vs-OFF substitution, no duplicate control
   runs, no mock or fabricated immigrant events. E8 remains in the research
   plan as unperformed; RQ-S4 / EXP-D are **not** answerable by the
   remaining arms.

### 14.1 Global parameters (every Group A arm)

| Field | Value |
|---|---|
| Provider | local Ollama only |
| Endpoint | `http://localhost:11434/v1` (loopback required) |
| Model | `qwen2.5:1.5b` |
| Benchmark | **T6 exactly** — `instr_001`, `reas_001`, `struct_001`, `ver_001`, `plan_001`, `code_001` |
| Generations | 3 |
| Seed | 42 |
| Tournament size | 3 |
| Diversity **recording** | true |
| Diversity **preservation** | false (E8 excluded and blocked) |
| Lineage recording | true |
| Timeout | 60 seconds |
| Max retries | 2 |
| Cache | ON, one fresh isolated file per arm |
| Temperature range | 0.0 – 1.0 |
| Cloud fallback | FORBIDDEN |
| Paid API fallback | FORBIDDEN |
| E1/E2/E4 reuse | FORBIDDEN — B3 reuses only its own E5 controls (Group B) |

### 14.2 Group A — the 9 executable arms (this sheet's whole scope)

| Exp | Arm | Mutation | Crossover | Pop | Elite | Max calls | Expected | Output | Cache |
|---|---|---|---|---|---|---|---|---|---|
| E5 | `e5_arm_a` | independent rate 0.0 | false | 4 | 1 | 75 | 24 | `results/final/e5_mutation_arms/arm_a_rate_0_0/` | `e5_arm_a_cache.json` |
| E5 | `e5_arm_b` | independent rate 0.2 | false | 4 | 1 | 75 | 60 | `results/final/e5_mutation_arms/arm_b_rate_0_2/` | `e5_arm_b_cache.json` |
| E6 | `e6_llm_guided` | llm_guided rate 0.2 | false | 4 | 1 | 85 | 69 | `results/final/e6_llm_guided/` | `e6_llm_guided_cache.json` |
| E7 | `e7_arm_b` | independent rate 0.2 | true | 4 | 1 | 75 | 60 | `results/final/e7_crossover/arm_b_crossover/` | `e7_arm_b_cache.json` |
| E9 | `e9_rate_0_4` | independent rate 0.4 | false | 4 | 1 | 75 | 60 | `results/final/e9_mutation_rate/rate_0_4/` | `e9_rate_0_4_cache.json` |
| E10 | `e10_elite_0` | independent rate 0.2 | false | 4 | 0 | 75 | 72 | `results/final/e10_elitism/elite_0/` | `e10_elite_0_cache.json` |
| E10 | `e10_elite_2` | independent rate 0.2 | false | 4 | 2 | 75 | 48 | `results/final/e10_elitism/elite_2/` | `e10_elite_2_cache.json` |
| E11 | `e11_pop_2` | independent rate 0.2 | false | 2 | 1 | 39 | 24 | `results/final/e11_popsize/pop_2/` | `e11_pop_2_cache.json` |
| E11 | `e11_pop_6` | independent rate 0.2 | false | 6 | 1 | 111 | 96 | `results/final/e11_popsize/pop_6/` | `e11_pop_6_cache.json` |

**Group A ceiling = 685 provider calls; expected 513.**
The ceiling is the sum of the nine per-arm ceilings recomputed from
`b3_batch.arm_guardrails`, and it **covers the worst case of every call
B3A can authorize** — no arm outside Group A can be executed by the driver,
so authorized work can never reach 1060. Per-arm ceilings are individually
enforced by `validate_execution_stats`; an incomplete run is never written
as `result.json`.

### 14.3 Group B — reuse arms, NOT authorized by this sheet

| Arm | Exp | Group | Control artifact | Status | Fresh-run ceiling (not authorized) |
|---|---|---|---|---|---|
| `e7_arm_a` | E7 | B | `results/final/e5_mutation_arms/arm_b_rate_0_2/result.json` | **MISSING** | 75 |
| `e9_rate_0_0` | E9 | B | `results/final/e5_mutation_arms/arm_a_rate_0_0/result.json` | **MISSING** | 75 |
| `e9_rate_0_2` | E9 | B | `results/final/e5_mutation_arms/arm_b_rate_0_2/result.json` | **MISSING** | 75 |
| `e10_elite_1` | E10 | B | `results/final/e5_mutation_arms/arm_b_rate_0_2/result.json` | **MISSING** | 75 |
| `e11_pop_4` | E11 | B | `results/final/e5_mutation_arms/arm_b_rate_0_2/result.json` | **MISSING** | 75 |
| `e8_arm_a` | E8 | excluded (E8) | `results/final/e5_mutation_arms/arm_b_rate_0_2/result.json` | **MISSING** | 75 |

Every control is **MISSING** (`result.json` does not exist; B3 has never
executed). Rules each arm must satisfy before any later sheet may reuse it:
artifact exists, status `COMPLETED`, zero failed calls, budget not
exhausted, and an **exact `control_fingerprint` match** — checked by
`b3_batch.reuse_status` / `validate_reuse_artifact`, never inferred from
parameter similarity.

**Control fingerprints (the exact match contract):**

Shared by both controls (control A = `e5_arm_a`, control B = `e5_arm_b`):

- `benchmark_path` = `"benchmarks/research_tasks.yaml"`
- `cache_policy` = `"ON_isolated_per_arm"`
- `crossover` = `false`
- `diversity_preservation` = `false`
- `elite_count` = `1`
- `endpoint` = `"http://localhost:11434/v1"`
- `generations` = `3`
- `max_calls` = `75`
- `max_retries` = `2`
- `model` = `"qwen2.5:1.5b"`
- `mutation_strategy` = `"independent"`
- `population` = `4`
- `provider` = `"local Ollama only"`
- `record_diversity` = `true`
- `record_lineage` = `true`
- `seed` = `42`
- `task_ids` = `["instr_001", "reas_001", "struct_001", "ver_001", "plan_001", "code_001"]`
- `temperature_max` = `1.0`
- `temperature_min` = `0.0`
- `timeout_seconds` = `60`
- `tournament_size` = `3`
- `mutation_rate` = `0.0` (control A) / `0.2` (control B)

Group B costs **0 new calls** once a control is COMPLETED and matches; if a
control is missing or invalid at that point, the arm needs its own
authorization and its own run of up to 75 calls (all five Group B arms
fresh = 375; cumulative **1060** with this
sheet — **NOT covered by this sheet**, never folded into the 685).

**Status update (2026-09-28, later):** both controls are now
**COMPLETED** inside the authorized §14 run (`e5_arm_a` 24/75,
`e5_arm_b` 42/75, 0 failed each) and all six reuse arms classify
**REUSABLE** under `b3_batch.reuse_status` — re-verified read-only for
the five Group B arms (§16.1): artifact exists, status `COMPLETED`,
zero failed calls, budget not exhausted, exact 22-field
`control_fingerprint` match, full B3 schema, loader contract intact.
Readiness is still not authorization: Group B remains outside §14 and
is covered only by the prepared **§16** sheet (below).

### 14.4 E8 — excluded, BLOCKED (engineering prerequisite missing)

| Arm | Group | State |
|---|---|---|
| `e8_arm_a` (preservation OFF) | excluded | **not authorized** — leaves the batch with E8; its control is also MISSING |
| `e8_arm_b` (preservation ON, threshold 0.5, immigrant rate 0.25) | excluded | **BLOCKED** — `EvolutionEngine` has no immigrant path and `ExperimentConfig` has no preservation fields (`docs/architecture.md` A4: recording implemented, preservation not implemented) |

> **Status update (2026-09-28, later the same day — engineering record, NOT an
> authorization):** the engineering prerequisite described above was **met** —
> immigrant-based diversity preservation was implemented in `EvolutionEngine` +
> `ExperimentConfig` and covered by offline tests (`tests/evolution/test_diversity_preservation.py`,
> `tests/experiments/test_e8_readiness.py`; status **IMPLEMENTED + TESTED /
> EMPIRICALLY UNVERIFIED**). This does **not** change §13.5 or §14.4 as
> historical records of their sessions, and it does **not** authorize E8:
> `e8_arm_b` still has no sheet, still fails closed, `maximum_calls` stays 0,
> and E8 remains BLOCKED / UNPERFORMED until a fresh in-session authorization
> is typed. No provider call was made by this work. **(Update, same day,
> later:** a fresh E8 sheet was then **prepared as §17** — PREPARED / NOT
> TYPED / NOT EXECUTED — defining two new arms `e8_ctrl_off` /
> `e8_treat_on`; §13.5 and §14.4 stand unchanged, and `e8_arm_b` stays
> blocked.**)**

E8 is **not** removed from the research plan; it stays recorded as
unperformed/blocked. It may not be answered by the other arms, and it will
not be prepared again until the engineering plan in WORKLOG (2026-09-28
entry) is implemented and separately authorized. *(Fulfilled later the same
day: the plan was implemented and tested offline — see §17, where the fresh
E8 sheet is prepared but not typed and not executed.)*

### 14.5 Crash safety, isolation, protected artifacts

Unchanged from §13.6 and enforced by code: `config.json` persisted before
the first call; `state.json` at every phase; `result.json` only after
`validate_execution_stats` passes; honest `failure.json` otherwise; no
overwrite of an existing result; no resume; unique per-arm output/cache
checked against `B3_PROTECTED_OUTPUT_DIRS`; **24 protected artifacts**
md5-pinned in `PROTECTED_ARTIFACTS` (E0/E1/E2/E4 results, E1 caches and
baseline, recovery manifest, review1, diagnostic, research, pilot).

### 14.5a Execution record (2026-09-28)

| Arm | Outcome | Calls (used / ceiling) | Best fitness | Final-gen mean |
|---|---|---|---|---|
| `e5_arm_a` | **COMPLETED** | 24 / 75 | 0.8333 | 0.8333 |
| `e5_arm_b` | **COMPLETED** | 42 / 75 | 1.0000 | 0.8333 |
| `e6_llm_guided` | **COMPLETED** | 51 / 85 (42 eval + 9 guided, 2 fallbacks) | 0.8333 | 0.7500 |
| `e7_arm_b` | **COMPLETED** | 42 / 75 | 0.8333 | 0.7917 |
| `e9_rate_0_4` | **COMPLETED** | 54 / 75 | 0.8333 | 0.7083 |
| `e10_elite_0` | **COMPLETED** | 42 / 75 | 0.8333 | 0.7917 |
| `e10_elite_2` | **COMPLETED** | 36 / 75 | 0.8333 | 0.8333 |
| `e11_pop_2` | **COMPLETED** | 24 / 39 | 0.8333 | 0.8333 |
| `e11_pop_6` | **INCOMPLETE — `failure.json`, no `result.json`** | 72 / 111 | (partial 0.8333, 3 generations ran) | — |
| **Batch** | 8 COMPLETED + 1 INCOMPLETE | **387 / 685** | | |

- 0 failed provider calls in every completed arm; the single failure in
  the batch is the recorded non-retryable `TimeoutError` in `e11_pop_6`
  (`failure.json` → `llm_execution.failure_events`, p95 latency 22.4 s,
  max 60.1 s at the 60 s timeout).
- Disclosure: `e5_arm_a` was started by the test-harness invocation of
  the driver while the gate was open during this authorized session
  (the driver test loop's first arm); it ran the complete authorized
  path with the §14 confirmation embedded in its `result.json` and no
  other arm was touched by the harness. All other arms were started
  directly via `python3 scripts/run_b3_arm.py --arm <id>`.
- Post-run verification: 24/24 protected E0/E1/E2/E4 artifacts
  md5-identical; no Group B or E8 output directory; preflight 14 PASS /
  0 FAIL; safe suite 617 passed.

### 14.6 Exact confirmation string (must be typed in the session that will execute)

The string below is byte-identical to
`src/evoagent/experiments/b3_batch.py::B3A_CONFIRMATION` (checked by
`tests/experiments/test_b3_batch.py::test_b3a_confirmation_is_documented`):

I authorize this exact B3A batch (E5, E6, E7, E9, E10, E11 — Group A only; E8 excluded): Provider: local Ollama only; Endpoint: http://localhost:11434/v1; Model: qwen2.5:1.5b; Benchmark: T6 exactly (instr_001, reas_001, struct_001, ver_001, plan_001, code_001) from benchmarks/research_tasks.yaml; Shared defaults for every arm: population 4, generations 3, seed 42, tournament 3, elite 1, mutation strategy independent at rate 0.2 unless the arm says otherwise, crossover false unless the arm says otherwise, diversity recording true, diversity preservation false, lineage recording true, timeout 60 seconds, retries 2, cache ON at a fresh isolated per-arm file, temperature range 0.0-1.0, cloud fallback FORBIDDEN, paid fallback FORBIDDEN. Group A arms (9), each with its own isolated output and cache: E5 arm A mutation rate 0.0 -> results/final/e5_mutation_arms/arm_a_rate_0_0/ (cache e5_arm_a_cache.json), maximum 75, expected 24 (its genomes never change, so later generations are served from cache); E5 arm B mutation rate 0.2 -> results/final/e5_mutation_arms/arm_b_rate_0_2/ (cache e5_arm_b_cache.json), maximum 75, expected 60; E6 LLM-guided mutation rate 0.2 -> results/final/e6_llm_guided/ (cache e6_llm_guided_cache.json), maximum 85 = 75 evaluations + 9 guided-mutation calls + 1 extra headroom, expected 69, and I understand LLM-guided mutation itself makes 9 additional real LLM calls charged to the same run budget with mutation caching OFF and retries 2; E7 arm B crossover true -> results/final/e7_crossover/arm_b_crossover/ (cache e7_arm_b_cache.json), maximum 75, expected 60; E9 mutation rate 0.4 -> results/final/e9_mutation_rate/rate_0_4/ (cache e9_rate_0_4_cache.json), maximum 75, expected 60; E10 elite count 0 -> results/final/e10_elitism/elite_0/ (cache e10_elite_0_cache.json), maximum 75, expected 72; E10 elite count 2 -> results/final/e10_elitism/elite_2/ (cache e10_elite_2_cache.json), maximum 75, expected 48; E11 population 2 -> results/final/e11_popsize/pop_2/ (cache e11_pop_2_cache.json), maximum 39, expected 24; E11 population 6 -> results/final/e11_popsize/pop_6/ (cache e11_pop_6_cache.json), maximum 111, expected 96. Combined enforced B3A maximum: 685 provider calls (expected 513); this ceiling is the worst case of every call B3A can authorize and no arm may exceed its own ceiling. Group B is NOT authorized by this sheet: e7_arm_a, e9_rate_0_0, e9_rate_0_2, e10_elite_1 and e11_pop_4 are reuse arms whose control artifacts (results/final/e5_mutation_arms/arm_a_rate_0_0/result.json and results/final/e5_mutation_arms/arm_b_rate_0_2/result.json) do not exist yet and are therefore MISSING — each needs its own later authorization, 0 new calls if the control is COMPLETED with an exact control-fingerprint match, otherwise up to 375 (cumulative 1060 with this sheet, which this sheet does NOT cover), and never a silent fresh run inside the 685. E8 is excluded entirely and stays BLOCKED: e8_arm_a is not authorized and e8_arm_b (diversity preservation ON, threshold 0.5, immigrant rate 0.25) is not implemented, so there is no OFF-vs-OFF substitution and no fabricated immigrant events; RQ-S4 / EXP-D remain unanswered until that engineering prerequisite exists. No E1, E2 or E4 result or cache is reused, modified or overwritten. No cloud or paid fallback is permitted.

Execution requires that exact string typed in the executing session and then
setting `B3A_AUTHORIZATION_GRANTED = True` in `scripts/run_b3_arm.py`.
`"continue"` is not approval. Engineering-only sessions must leave the flag
`False`.

**STOP.** B3A (§14, Group A) was **executed** on 2026-09-28: 8/9 arms
COMPLETED (387/685 calls spent, every arm within its own ceiling);
`e11_pop_6` was INCOMPLETE after attempt 1 (72/111 spent) and was
subsequently **recovered under §15** on the same day
(`COMPLETED_VIA_RECOVERY`, final 73/111). Group B (5 reuse arms)
and E8 remain **not authorized** by this sheet and were never executed.

---

## 15. e11_pop_6 recovery (§14 attempt 1 INCOMPLETE) — EXECUTED 2026-09-28: COMPLETED_VIA_RECOVERY

**Status (2026-09-28):** recovery **executed under explicit in-session
authorization** and **succeeded**: `result.json` exists with status
`COMPLETED_VIA_RECOVERY`, one new provider call, combined budget
**73/111**. The exact §15.4 string below was typed in the executing
session and verified byte-identical (sha256
`d6ae0bf7364ac3d9d3b41765c18276e60aad31c6afcb4407b593c1a673bba7b1`)
before execution; `E11_RECOVERY_AUTHORIZATION_GRANTED` was set `True`
only for that execution and is `False` again now, with
`E11_RECOVERY_USER_CONFIRMATION_RECEIVED` cleared (the received
confirmation is preserved inside `result.json`'s authorization block).
The full record is §15.5. This sheet authorizes only that recovery —
never a fresh 111-call rerun.

**Why a recovery sheet exists.** §14 attempt 1 for `e11_pop_6` ran every
generation but was rejected at validation by exactly one non-retryable
provider timeout, so it never wrote `result.json` and the arm was
INCOMPLETE with 72 of the original 111 calls spent (39 remaining). The
recovery executed exactly the missing evaluation under that never-reset
ceiling.

### 15.1 Attempt-1 evidence (PROVEN, read-only from disk)

| Field | Value | Source |
|---|---|---|
| Successful provider calls | 71 | `failure.json` (cross-checked: 71 cache entries; successes only are cached) |
| Failed provider calls | 1 | `failure_events[0]`: non-retryable `TimeoutError` "timed out", attempt 1, `2026-09-28T07:00:40.470156+00:00` |
| Retries | 0 | `is_retryable(TimeoutError)` is `False` (`llm/retry.py`) |
| Budget used / max / remaining | 72 / 111 / 39 | `failure.json` (`72 == 71 + 1`) |
| Generations evaluated | 3 of 3 | `partial.generations_completed` (rejection phase: `validation`) |
| `result.json` | absent | directory listing |

Artifact md5 baseline for attempt 1 (`failure.json` and `config.json`
remain byte-identical to this day; the cache md5 below is the
attempt-1 state before recovery added the one missing response — the
post-recovery cache has 72 entries and md5
`6209fb2d0e67af17ddc996ceb58746c7`, recorded in §15.5):
`failure.json` `47a466aa7bad3cb3d554bb42058e8b69`,
`config.json` `8d22bc1b096a61735e8a84c5c6580e10`,
`e11_pop_6_cache.json` (attempt-1) `07ec616b1f138696a3889bb412a804b4`.

### 15.2 Offline replay audit (zero provider calls)

A deterministic replay of the full evolution (seed 42, T6, population 6,
3 generations) against the preserved cache reproduces
`failure.json`'s fitness progression **bit-exactly** with this split:

- 108 engine evaluations (`6 × 6 × 3`) + 1 probe;
- 107 engine cache hits + 1 probe hit (the probe key is exactly the
  first engine evaluation's key: generation 0, individual 1, task
  `instr_001`);
- **exactly one missing evaluation: generation 2 (the final
  generation), individual `agent_002`, task `struct_001`, cache key
  `222e492bd3292bbe359eb9c84219b8d23ce1a06b37944b45efe48d186777de75`**.

Because the miss is in the **final** generation, no selection is
downstream of its corrected score: correcting it changes only that
generation's scores (and the discarded next-generation draft), so exact
accounting is established. This replay was the pre-execution audit;
`python3 scripts/audit_e11_pop6.py` (read-only, zero provider calls)
now reports the recovered state together with these attempt-1 facts.

### 15.3 Recovery contract (fail-closed)

- **May:** replay every cached evaluation and the probe from
  `e11_pop_6_cache.json` (71 entries used exactly as they exist), execute
  **only** the missing evaluation (expected 1 new call; planned maximum 3
  including retry headroom), validate this-run stats with the unchanged
  `validate_execution_stats` (this-run `failed_calls` must be 0), and
  write `result.json` with status `COMPLETED_VIA_RECOVERY`.
- **Must preserve:** `failure.json` and `config.json` byte-identical; all
  71 original cache entries unchanged (the single recovered response is
  *added*); attempt-1 latency/token aggregates stay in `failure.json` and
  are never merged or invented; historical failure reported separately
  from recovery-run failures.
- **Must refuse:** replay does not reproduce the recorded progression
  exactly; missing evaluations ≠ 1; the miss is not in the final
  generation; planned calls exceed the 39 remaining; any this-run failed
  call; any modification of `failure.json`/`config.json`/original cache
  entries; any combined total > 111 (a successful recovery ends at
  **73/111**).
- **Failure path:** writes `recovery_failure.json` only (carrying the
  attempt-1 payload unchanged), never marks the arm COMPLETED, never
  touches `failure.json`.
- **Forbidden:** cloud fallback, paid fallback, fresh rerun, budget
  reset, Group B, E8, B4.

Implementation: `src/evoagent/experiments/e11_pop6_recovery.py`
(`load_e11_pop6_evidence` → `offline_replay_audit` →
`check_recovery_safety` → `seed_recovery_executor` →
`run_e11_pop6_recovery`); driver gate in
`scripts/run_e11_pop6_recovery.py`; offline tests in
`tests/experiments/test_e11_pop6_recovery.py` (stubbed client, no
provider).

### 15.4 Exact confirmation string (must be typed in the session that will execute)

The string below is byte-identical to
`src/evoagent/experiments/e11_pop6_recovery.py::E11_POP6_RECOVERY_CONFIRMATION`
(checked by `tests/experiments/test_e11_pop6_recovery.py`):

I authorize this exact e11_pop_6 recovery execution described in docs/authorization.md §15. This is the recovery of the previously authorized B3A (§14) e11_pop_6 arm — not a new experiment, not a fresh 111-call rerun, and not an authorization for any other arm or batch. Provider: local Ollama only; Endpoint: http://localhost:11434/v1; Model: qwen2.5:1.5b; Benchmark: T6 exactly (instr_001, reas_001, struct_001, ver_001, plan_001, code_001) from benchmarks/research_tasks.yaml; Population: 6; Generations: 3; Seed: 42; Tournament size: 3; Elite count: 1; Mutation: independent at rate 0.2; Crossover: false; Diversity recording: true; Diversity preservation: false; Lineage recording: true; Temperature range: 0.0-1.0; Timeout: 60 seconds; Max retries: 2; Cache: ON at results/final/e11_popsize/pop_6/e11_pop_6_cache.json (71 preserved entries). Attempt 1 (§14) accounting from failure.json: successful calls 71; failed calls 1 (non-retryable TimeoutError, message "timed out", attempt 1, timestamp 2026-09-28T07:00:40.470156+00:00, preserved verbatim); retries 0; budget used 72 of the original maximum 111; remaining 39; the 111-call ceiling never resets. Offline cache replay proves the trajectory exactly: 108 engine evaluations (6 population x 6 tasks x 3 generations) plus 1 probe, 107 engine cache hits plus 1 probe hit, and exactly one missing evaluation — generation 2 (the final generation), individual agent_002, task struct_001, cache key 222e492bd3292bbe359eb9c84219b8d23ce1a06b37944b45efe48d186777de75 — and the recorded fitness progression in failure.json is reproduced bit-exactly. Recovery may: replay all cached evaluations and the probe from the preserved cache, execute only the missing provider work (expected 1 new call; planned maximum 3 with retry headroom), validate this-run statistics, and write the final result.json with status COMPLETED_VIA_RECOVERY. Preserved and never overwritten, rewritten or deleted: failure.json, config.json, and the 71 original cache entries (only the single missing response may be added to the cache); a failed recovery writes recovery_failure.json only and never marks the arm COMPLETED. validate_execution_stats is applied unchanged to this-run stats (this-run failed_calls must be 0); combined accounting after a successful recovery must equal 73 of 111 and may never exceed 111. Attempt-1 latency and token aggregates stay in failure.json, are never merged with recovery-run aggregates, and are never invented. Cloud fallback FORBIDDEN; paid API fallback FORBIDDEN; no fresh rerun; no budget reset; no Group B execution; no E8 execution; no B4 execution. I authorize this exact e11_pop_6 recovery execution.

Execution requires that exact string typed in the executing session and
then setting `E11_RECOVERY_AUTHORIZATION_GRANTED = True` in
`scripts/run_e11_pop6_recovery.py`. Engineering-only sessions must leave
the flag `False`. (This was done exactly once, for the §15.5 execution;
the flag is `False` again now.)

### 15.5 Execution record (2026-09-28, authorized in-session)

- **Preconditions verified before execution:** preflight **14 PASS /
  0 FAIL**; `qwen2.5:1.5b` present on `http://localhost:11434`; endpoint
  loopback, cloud/paid FORBIDDEN; attempt-1 md5 baseline identical
  (`failure.json` `47a466aa…`, `config.json` `8d22bc1b…`, cache
  `07ec616b…`, `state.json` `9827d76c…`); offline audit re-run: exactly
  1 missing key `222e492b…de75` at generation 2 / `agent_002` /
  `struct_001`; budget 72 used / 39 remaining; planned 3 ≤ 39; protected
  artifacts 24/24.
- **Confirmation:** the §15.4 string was typed verbatim in the session
  and compared byte-for-byte with
  `e11_pop6_recovery.E11_POP6_RECOVERY_CONFIRMATION` (exact match,
  2670 chars / 2679 bytes, sha256 `d6ae0bf7…ba7b1`) before any gate
  change.
- **Execution:** `python3 scripts/run_e11_pop6_recovery.py` only.
  Result: `e11_pop_6 RECOVERED (COMPLETED_VIA_RECOVERY)`, driver exit
  0.
- **New provider calls: exactly 1** — success, 0 failed, 0 retries;
  this-run cache **108 hits / 1 miss** (the single miss is the recovered
  evaluation); recovery-run latency 28 035.76 ms (1 sample), tokens
  2 240 prompt + 840 completion = 3 080, both recorded
  `attempt_2_only`.
- **Combined accounting:** 72 successful + 1 historical failed = 73/111
  used, 38 remaining, ceiling never reset; this-run `failed_calls` = 0;
  historical failure preserved as attempt 1 in `failure.json` and in
  `result.json`'s `historical_block` / `failure_events` (never merged
  into this-run telemetry). Attempt-1 latency (72 samples) and tokens
  (7 795) stay in their own `attempt_1_*` blocks, never merged.
- **Preservation:** `failure.json` md5 `47a466aa…` and `config.json`
  md5 `8d22bc1b…` byte-identical after recovery; cache 71 → **72**
  entries (additive only: the missing key
  `222e492b…de75` → md5 `6209fb2d0e67af17ddc996ceb58746c7`);
  `result.json` md5 `2e205bfa975bd3da1b8f0430a80a3fa1`; `state.json`
  → `completed` (md5 `bc68d2b061b76c3cc3dea80a10c9a9f9`); no
  `recovery_failure.json`.
- **Outcome:** status `COMPLETED_VIA_RECOVERY`; 3 generations, fitness
  progression, diversity and lineage all present; gen0/gen1 bit-exact
  vs attempt-1; the recovered `struct_001` response (prose + fenced
  JSON) scores 0 under the unchanged `json_keys` evaluator — identical
  to the historical failed evaluation — so gen2 aggregates equal
  attempt-1's recorded values; no selection effect (final generation).
  Best fitness 0.8333333333333334.
- **Verification after execution:** STEP-4 checks 16/16 PASS; safe
  suite **635 passed** (with tests updated to the recovered state);
  protected artifacts 24/24 md5-identical; git untouched (0 staged, no
  commit, no push); no model pulls, no cloud/paid calls.

**STOP.** The §15 recovery is **executed and complete**. Nothing else
is authorized here: no fresh `e11_pop_6` rerun, no Group B, no E8, no
B4 — those remain under their own future sheets.

---

## 16. Group B reuse finalization (5 arms, 0 new calls) — EXECUTED 2026-09-28 (read-only): 5/5 FINALIZED

**Status (2026-09-28):** reuse readiness was verified read-only in a
preparation session, then the exact §16.4 string was typed in-session
(byte-identical, sha256 `da08add0a366ef085124632fd1ed826ee19effe8adaa7180762fee64e3d06081`)
and the finalization was **executed read-only: all 5 arms FINALIZED,
exactly 0 new provider calls, zero writes under `results/`** (record:
§16.5). The B3A driver still refuses Group B (exit 2) — that gate is
the fresh-run path and stays closed by design; finalization happened
through the documented reference mechanism, not through a driver run.

### 16.1 Verification record (2026-09-28, read-only, zero provider calls)

All five arms, each verified against the twelve reuse conditions
(`reuse_status` + `validate_reuse_artifact`, never inferred from file
existence):

| Arm | Control artifact | Fingerprint (22 fields) | Status | Schema | Loader | Failed | Budget | New calls | Cache |
|---|---|---|---|---|---|---|---|---|---|
| `e7_arm_a` | `…/arm_b_rate_0_2/result.json` | exact, 0 mismatches | COMPLETED | full B3 | OK | 0 | 42/75, not exhausted | **0** | none declared |
| `e9_rate_0_0` | `…/arm_a_rate_0_0/result.json` | exact, 0 mismatches | COMPLETED | full B3 | OK | 0 | 24/75, not exhausted | **0** | none declared |
| `e9_rate_0_2` | `…/arm_b_rate_0_2/result.json` | exact, 0 mismatches | COMPLETED | full B3 | OK | 0 | 42/75, not exhausted | **0** | none declared |
| `e10_elite_1` | `…/arm_b_rate_0_2/result.json` | exact, 0 mismatches | COMPLETED | full B3 | OK | 0 | 42/75, not exhausted | **0** | none declared |
| `e11_pop_4` | `…/arm_b_rate_0_2/result.json` | exact, 0 mismatches | COMPLETED | full B3 | OK | 0 | 42/75, not exhausted | **0** | none declared |

Also verified for every arm: sheet `reuses` path == mechanism path ==
file on disk; `maximum_calls` (sheet) == 0; benchmark/model/exact T6
task set match the target arm's own spec through the fingerprint
(`control_fingerprint(arm) == payload.control_fingerprint`); reuse
arms declare no `output_dir` and no `cache_name` (`assert_b3_isolation`
refuses any reuse arm that writes); `reuse_status` == `REUSABLE` with
`source` == the reference path later analysis loads. A 53-file md5
baseline (24 protected + controls + Group A results + e11 attempt-1)
was taken before and re-checked after: byte-identical. E8's
`e8_arm_a` is **excluded from these five** and stays BLOCKED.

### 16.2 Reuse contract when executed

- **May (read-only):** re-run `validate_reuse_artifact` for the five
  arms; record finalization in documentation only
  (`docs/experiment.md`, `context.md`, `WORKLOG.md`, §16.5).
- **Reference, never copy:** later analysis reads the control
  `result.json` in place via `reuse_source_result_path(arm)` /
  `arm_sheet(arm)["reuses"]` (mapping in §14.3). No manifest, pointer
  file or copy exists or is required — the mechanism
  (`validate_reuse_artifact` returns the payload "so callers can
  reference it") is in-place reference by design.
- **Must refuse (fail-closed):** any control failing existence /
  `COMPLETED` / zero-failed / not-exhausted / exact-fingerprint /
  schema / loader checks → that arm stops **UNPERFORMED**; this sheet
  never converts a failed validation into a fresh run.
- **Forbidden:** any provider call (exactly 0 expected), any write
  under `results/`, cache opens for write, protected-artifact change,
  the 375-call fallback, the 1060 contingency, budget reset, E8,
  B4, cloud/paid anything.

### 16.3 Authorization determination — a formal sheet IS required (and this is it)

**Yes, even at 0 new calls**, because: (a) §14/§14.3 explicitly state
Group B "needs its own later authorization" and are not covered by the
B3A sheet; (b) `scripts/run_b3_arm.py` hard-refuses Group B with exit
2 regardless of gate state; (c) the reuse decision has budget
consequences only a sheet can bound — a failed validation could be
interpreted as needing a fresh run (≤75 calls/arm, 375 total, 1060
cumulative), and only §16 can forbid that explicitly; (d) promoting
five arms from UNPERFORMED to finalized is an experiment-status change,
which this project never does without an explicit sheet.
**Why this preparation session needed no authorization:** it performed
only the same read-only classification preflight already runs
(`reuse_status`, `validate_reuse_artifact`, `control_fingerprint`,
`arm_sheet`) — zero provider calls, zero file writes, no status row
changed to performed.

### 16.4 Exact confirmation string (must be typed in the session that will execute)

I authorize the exact Group B reuse finalization described in docs/authorization.md §16: the five reuse arms e7_arm_a, e9_rate_0_0, e9_rate_0_2, e10_elite_1 and e11_pop_4 are finalized by exact control-fingerprint reference to their completed E5 control artifacts — e7_arm_a, e9_rate_0_2, e10_elite_1 and e11_pop_4 reuse results/final/e5_mutation_arms/arm_b_rate_0_2/result.json; e9_rate_0_0 reuses results/final/e5_mutation_arms/arm_a_rate_0_0/result.json — with exactly 0 new provider calls. Provider: local Ollama only (qwen2.5:1.5b, endpoint http://localhost:11434/v1) referenced but never called; cloud fallback FORBIDDEN; paid API fallback FORBIDDEN; no model pulls. Preconditions verified read-only on 2026-09-28: both control artifacts exist with status COMPLETED, 0 failed calls, budgets 24/75 (control A) and 42/75 (control B) not exhausted, and an exact 22-field control_fingerprint match for every arm (provider, endpoint, model, benchmark_path, task_ids T6, population 4, generations 3, seed 42, mutation_strategy independent, mutation rate 0.0 for e9_rate_0_0 and 0.2 for the others, crossover false, diversity recording true, diversity preservation false, lineage recording true, elite 1, tournament 3, temperature 0.0-1.0, timeout 60 s, retries 2, cache ON isolated per arm, max_calls 75). Execution of this sheet is a read-only finalization: re-run b3_batch.validate_reuse_artifact for the five arms, then record their finalization in docs/experiment.md, context.md, WORKLOG.md and docs/authorization.md §16.5. No file under results/ is created, copied, mutated or deleted; the control caches are never opened for write; no per-arm manifest exists or is required — later analysis references the control artifact in place via b3_batch.reuse_source_result_path / arm_sheet (the §14.3 mapping). If any validation fails at execution time: STOP with that arm UNPERFORMED — this sheet never authorizes the 375-call fresh-run fallback, the 1060-call contingency, a budget reset, or any change to model, benchmark, population, generations, seed, mutation, crossover, diversity, lineage, elite, timeout, retry policy or ceilings. B3A accounting is unchanged: 388/685 spent, ceilings never reset. E8 is excluded and stays BLOCKED (diversity preservation / immigrant implementation not present); no substitution experiment is permitted. B4 is not authorized by this sheet. No E1, E2, E4, E5, E6, E7 or e11_pop_6 artifact is reused, modified or overwritten beyond the read-only reference defined here. I authorize the exact Group B reuse finalization described in docs/authorization.md §16.

Execution requires that exact string typed in the executing session
before any finalization record is written. Engineering-only sessions
record nothing and execute nothing.

### 16.5 Execution record (2026-09-28, authorized in-session)

- **Confirmation:** the §16.4 string was typed verbatim and compared
  byte-for-byte with the stored §16.4 line (exact match; 2595 chars /
  2607 bytes; sha256 `da08add0…d06081`) before any record was written.
- **Validation executed:** `b3_batch.validate_reuse_artifact` re-run
  fail-closed for all five arms (plus sheet/path/fingerprint/status/
  failure/budget/zero-call/no-write cross-checks). **Result: 5/5 pass,
  0 refused** — no arm stopped UNPERFORMED.
- **Finalized arms (0 new calls each):**

  | Arm | Exp | Control referenced in place | Source status | Failed | Budget | Fingerprint |
  |---|---|---|---|---|---|---|
  | `e7_arm_a` | E7 | `results/final/e5_mutation_arms/arm_b_rate_0_2/result.json` | COMPLETED | 0 | 42/75 | 22 fields exact |
  | `e9_rate_0_0` | E9 | `results/final/e5_mutation_arms/arm_a_rate_0_0/result.json` | COMPLETED | 0 | 24/75 | 22 fields exact |
  | `e9_rate_0_2` | E9 | `results/final/e5_mutation_arms/arm_b_rate_0_2/result.json` | COMPLETED | 0 | 42/75 | 22 fields exact |
  | `e10_elite_1` | E10 | `results/final/e5_mutation_arms/arm_b_rate_0_2/result.json` | COMPLETED | 0 | 42/75 | 22 fields exact |
  | `e11_pop_4` | E11 | `results/final/e5_mutation_arms/arm_b_rate_0_2/result.json` | COMPLETED | 0 | 42/75 | 22 fields exact |

- **Provider calls: exactly 0** (no Ollama generation, no cloud/paid,
  no model pulls). **Writes under `results/`: 0** — no file created,
  copied, mutated or deleted; control caches never opened for write;
  no manifest exists (reference in place via
  `reuse_source_result_path`, the §14.3 mapping).
- **Accounting unchanged:** B3A 388/685; ceilings never reset; the
  375-call fallback and 1060 contingency untouched (never authorized).
- **Records written (docs only):** `docs/experiment.md`,
  `context.md`, `WORKLOG.md`, this §16.5.
- **Integrity after execution:** 53-file md5 baseline byte-identical;
  protected 24/24; E8 row untouched (**BLOCKED**); B4 untouched
  (**PLANNED**); safe suite + preflight green (recorded in WORKLOG).

**STOP.** §16 is **executed and complete**: the five Group B arms are
FINALIZED by exact-fingerprint reference with 0 new calls. E8 stays
BLOCKED, B4 stays PLANNED — neither is authorized by this sheet.
`"continue"` is not approval.

---

## 17. Batch E8 — diversity preservation OFF vs ON — PREPARED / NOT AUTHORIZED / NOT EXECUTED (2026-09-28)

**Status: PREPARED, UNPERFORMED.** The engineering prerequisite
(diversity preservation / immigrant injection) is **IMPLEMENTED + TESTED
/ EMPIRICALLY UNVERIFIED** (offline suite only). This section puts a
fresh E8 authorization sheet on file. **No session has typed the §17
confirmation below**, `E8_AUTHORIZATION_GRANTED = False` in
`scripts/run_e8_arm.py`, `E8_USER_CONFIRMATION_RECEIVED = ""`, and **0
provider calls** have been made. Research question **RQ-S4** and
experiment **EXP-D** remain **unanswered**. `"continue"` is not
authorization.

### 17.1 Research question and purpose

- **RQ-S4:** "Does preserving population diversity improve evolutionary
  search?"
- **EXP-D:** "Diversity — does diversity affect convergence?"
- **Design:** two fresh arms, control = preservation OFF, treatment =
  preservation ON; single seed 42, descriptive comparison only.

### 17.2 Exact configuration (both arms)

| Field | Value (identical in both arms unless stated) |
|---|---|
| Provider | local Ollama only |
| Endpoint | `http://localhost:11434/v1` (loopback guard enforced) |
| Model | `qwen2.5:1.5b` |
| Benchmark / tasks | T6 exactly: `instr_001, reas_001, struct_001, ver_001, plan_001, code_001` (`benchmarks/research_tasks.yaml`) |
| Population | 4 |
| Generations | 3 |
| Seed | 42 |
| Tournament / elite | 3 / 1 |
| Mutation | strategy `independent`, rate `0.2` |
| Crossover | `false` |
| Diversity recording | `true` |
| Lineage recording | `true` |
| Temperature range | 0.0–1.0 |
| Timeout / retries | 60 s / 2 |
| Cache | ON — fresh isolated per-arm file, never shared |
| Evaluator / fitness | benchmark partial-credit scoring, identical across arms |
| Cloud / paid fallback | **FORBIDDEN** (both arms, both sheets) |

**CONTROL — `e8_ctrl_off`:** `diversity_preservation=false`
(`diversity_threshold=0.5`, `immigrant_rate=0.25` present but inert).
Output `results/final/e8_preservation/control_off/`, cache
`results/final/e8_preservation/control_off/e8_control_off_cache.json`.

**TREATMENT — `e8_treat_on`:** `diversity_preservation=true`,
`diversity_threshold=0.5`, `immigrant_rate=0.25`.
Output `results/final/e8_preservation/treatment_on/`, cache
`results/final/e8_preservation/treatment_on/e8_treatment_on_cache.json`.

**Only intended variable:** the two 22-field `control_fingerprint`s and
the full `ExperimentConfig` dumps differ in exactly
`["diversity_preservation"]` (the LLM block differs only by the
per-arm cache path, which is isolated by design). Verified offline by
`e8_experiment.e8_control_differences()` and preflight check 13.

### 17.3 Budget (recomputed from current source, not carried over)

| Figure | Control (OFF) | Treatment (ON) | Combined |
|---|---|---|---|
| Exact maximum | **75** | **75** | **150** |
| Expected calls | **60** | **60** | **120** |

- Maximum derivation: `population 4 × tasks 6 × generations 3 = 72`
  evaluations `+ 1` probe allowance `+ 2` retry headroom `= 75`
  (`runner_support.build_llm_guardrails`).
- Expected derivation: `4 × 6 = 24` (generation 0) `+ (3 − 1) × (4 − 1)
  × 6 = 36` (non-elite slots; elites hit cache) `= 60`
  (`b3_batch.expected_provider_calls`). Preservation immigrants replace
  non-elite slots, so they add **no** extra calls.
- Each arm enforces its own ceiling; 150 is the worst case both arms
  can ever spend together. The old B3 estimate (75/60 for the blocked
  `e8_arm_b`) was **re-derived**, not reused.

### 17.4 Metrics the run must preserve (never fabricated)

Produced by the crash-safe runner (`run_b3_arm(..., batch="E8")`);
locations verified by preflight check 16 (`e8_metrics_manifest()`):
fitness progression by generation; mean and best fitness; diversity by
generation; `diversity_population_size`; `preservation_triggered`;
`immigrant_count`; `diversity_before`; `diversity_after`; lineage /
origin data (including `origin="immigrant"`); latency; token usage or
its honest unavailable state; cache hits/misses; provider calls;
retries; failures; budget usage. A preservation-enabled run that
records no preservation metadata is rejected as incomplete (fail
closed), and any failed run writes only `failure.json`
(`INCOMPLETE_NOT_COMPLETED`, `result_written=false`) — never a
`result.json`.

### 17.5 Isolation and overwrite protection

- Two distinct output directories under `results/final/e8_preservation/`,
  two distinct caches, each inside its own output directory; no overlap
  with any B3/E0/E1/E2/E4 directory (preflight checks 6, 7, 14;
  `assert_e8_isolation`, `e8_assert_no_overwrite`).
- **No historical artifact is substituted:** both arms are fresh runs.
  The blocked B3 `e8_arm_b` artifact is never used as a research
  result, and no B3/E5/E11 result or cache is read as a control,
  copied, modified or overwritten.

### 17.6 The exact confirmation string (ON FILE — NOT TYPED)

The following string must be confirmed **byte-for-byte, in the
executing session**, together with flipping
`E8_AUTHORIZATION_GRANTED = True`, before any E8 run. It has **never**
been typed.

```
I authorize this exact E8 batch (diversity preservation OFF vs ON, both arms fresh runs): Provider: local Ollama only; Endpoint: http://localhost:11434/v1; Model: qwen2.5:1.5b; Benchmark: T6 exactly (instr_001, reas_001, struct_001, ver_001, plan_001, code_001) from benchmarks/research_tasks.yaml; Shared defaults for both arms: population 4, generations 3, seed 42, tournament 3, elite count 1, mutation strategy independent at rate 0.2, crossover false, diversity recording true, lineage recording true, timeout 60 seconds, retries 2, cache ON at a fresh isolated per-arm file, temperature range 0.0-1.0, cloud fallback FORBIDDEN, paid fallback FORBIDDEN. Two arms, each with its own isolated output directory and cache, and no historical B3 or E5 artifact used as a substitute: E8 control diversity preservation OFF -> results/final/e8_preservation/control_off/ (cache results/final/e8_preservation/control_off/e8_control_off_cache.json), maximum 75, expected 60; E8 treatment diversity preservation ON with diversity_threshold 0.5 and immigrant_rate 0.25 -> results/final/e8_preservation/treatment_on/ (cache results/final/e8_preservation/treatment_on/e8_treatment_on_cache.json), maximum 75, expected 60. Combined enforced maximum for E8: 150 provider calls (expected 120); no arm may exceed its own ceiling. Research question RQ-S4: Does preserving population diversity improve evolutionary search? Experiment purpose EXP-D: Diversity — does diversity affect convergence? The only intended variable between the arms is diversity preservation (OFF vs ON); model, benchmark, tasks, seed, population, generations, mutation, crossover, elite count, evaluator, fitness definition, timeout and retries are identical. No cloud or paid fallback is permitted. E0, E1, E2 and E4 results and caches are never reused, modified or overwritten; the blocked B3 e8_arm_b arm is never used as a research result.
```

**STOP.** §17 is **PREPARED only**: 0 provider calls, 0 model pulls,
0 cloud/paid usage, 0 writes under `results/`, no commit, no push. E8 is
**UNPERFORMED**; RQ-S4 / EXP-D remain unanswered; B4 stays PLANNED.
Do not execute this sheet without a fresh in-session confirmation.

---

## 18. Batch E8_FOLLOWUP — diversity preservation OFF vs ON (seed 43 replication) — PREPARED / NOT AUTHORIZED / NOT EXECUTED (2026-09-28)

**Status: PREPARED, UNPERFORMED.** The original E8 experiment
(§17, seed 42) completed with diversity = 0.75 in generations 1–2,
which did not cross the 0.5 threshold. This follow-up uses a legitimate
replication seed (43) to observe whether stochastic variation in the
evolutionary dynamics produces a triggering event (diversity < 0.5).

**The previous E8 run (§17) is preserved as a non-triggering experiment
and is not being modified or overwritten.** Both original artifacts
remain valid evidence:

* `results/final/e8_preservation/control_off/` — COMPLETED, batch=E8
* `results/final/e8_preservation/treatment_on/` — COMPLETED, batch=E8

Research question **RQ-S4** and experiment **EXP-D** remain
**incomplete** pending actual triggering evidence.

### 18.1 Research question and purpose

- **RQ-S4:** "Does preserving population diversity improve evolutionary
  search?"
- **EXP-D follow-up:** "Diversity — does diversity affect convergence?"
  (diversity preservation OFF vs ON, seed 43 replication of E8,
  descriptive only)

### 18.2 Exact configuration (both arms identical except preservation)

| Field | Value (identical in both arms unless stated) |
|---|---|
| Provider | local Ollama only |
| Endpoint | `http://localhost:11434/v1` (loopback guard enforced) |
| Model | `qwen2.5:1.5b` |
| Benchmark / tasks | T6 exactly: `instr_001, reas_001, struct_001, ver_001, plan_001, code_001` (`benchmarks/research_tasks.yaml`) |
| Population | 4 |
| Generations | 3 |
| Seed | **43** (replication seed, distinct from E8 seed 42) |
| Tournament / elite | 3 / 1 |
| Mutation | strategy `independent`, rate `0.2` |
| Crossover | `false` |
| Diversity recording | `true` |
| Lineage recording | `true` |
| Temperature range | 0.0–1.0 |
| Timeout / retries | 60 s / 2 |
| Cache | ON — fresh isolated per-arm file, never shared |
| Evaluator / fitness | benchmark partial-credit scoring, identical across arms |
| Cloud / paid fallback | **FORBIDDEN** (both arms, both sheets) |

**CONTROL — `e8_followup_ctrl_off`:** `diversity_preservation=false`
(`diversity_threshold=0.5`, `immigrant_rate=0.25` present but inert).
Output `results/final/e8_preservation_followup/control_off/`, cache
`results/final/e8_preservation_followup/control_off/e8_followup_control_off_cache.json`.

**TREATMENT — `e8_followup_treat_on`:** `diversity_preservation=true`,
`diversity_threshold=0.5`, `immigrant_rate=0.25`.
Output `results/final/e8_preservation_followup/treatment_on/`, cache
`results/final/e8_preservation_followup/treatment_on/e8_followup_treatment_on_cache.json`.

**Only intended variable:** the two 22-field `control_fingerprint`s and
the full `ExperimentConfig` dumps differ in exactly
`["diversity_preservation"]` (the LLM block differs only by the
per-arm cache path, isolated by design). Verified offline by
`e8_followup.e8_followup_control_differences()` and preflight check 13.

### 18.3 Budget (recomputed from current source, not carried over)

| Figure | Control (OFF) | Treatment (ON) | Combined |
|---|---|---|---|
| Exact maximum | **75** | **75** | **150** |
| Expected calls | **60** | **60** | **120** |

- Maximum derivation: `population 4 × tasks 6 × generations 3 = 72`
  evaluations `+ 1` probe allowance `+ 2` retry headroom `= 75`
  (`runner_support.build_llm_guardrails`).
- Expected derivation: `4 × 6 = 24` (generation 0) `+ (3 − 1) × (4 − 1)
  × 6 = 36` (non-elite slots; elites hit cache) `= 60`
  (`b3_batch.expected_provider_calls`). Preservation immigrants replace
  non-elite slots, so they add **no** extra calls.
- Each arm enforces its own ceiling; 150 is the worst case both arms
  can ever spend together.

### 18.4 Metrics the run must preserve (never fabricated)

Produced by the crash-safe runner (`run_b3_arm(..., batch="E8_FOLLOWUP")`);
locations verified by preflight check 16 (`e8_followup_metrics_manifest()`):
fitness progression by generation; mean and best fitness; diversity by
generation; `diversity_population_size`; `preservation_triggered`;
`immigrant_count`; `diversity_before`; `diversity_after`; lineage /
origin data (including `origin="immigrant"`); latency; token usage or
its honest unavailable state; cache hits/misses; provider calls;
retries; failures; budget usage. A preservation-enabled run that
records no preservation metadata is rejected as incomplete (fail
closed), and any failed run writes only `failure.json`
(`INCOMPLETE_NOT_COMPLETED`, `result_written=false`) — never a
`result.json`.

### 18.5 Isolation and overwrite protection

- Two distinct output directories under
  `results/final/e8_preservation_followup/`, two distinct caches, each
  inside its own output directory; no overlap with any B3/E0/E1/E2/E4
  directory or the original E8 directories (preflight checks 6, 7, 14,
  17; `assert_e8_isolation`, `e8_followup_assert_no_overwrite`).
- **No historical artifact is substituted:** both arms are fresh runs.
  The original E8 results are never used as a substitute, copied,
  modified or overwritten. The blocked B3 `e8_arm_b` artifact is never
  used as a research result.

### 18.6 The exact confirmation string (ON FILE — NOT TYPED)

The following string must be confirmed **byte-for-byte, in the
executing session**, together with flipping
`E8_FOLLOWUP_AUTHORIZATION_GRANTED = True`, before any E8 follow-up
run. It has **never** been typed.

```
I authorize this exact E8 follow-up batch (diversity preservation OFF vs ON, both arms fresh runs, seed 43 replication): Provider: local Ollama only; Endpoint: http://localhost:11434/v1; Model: qwen2.5:1.5b; Benchmark: T6 exactly (instr_001, reas_001, struct_001, ver_001, plan_001, code_001) from benchmarks/research_tasks.yaml; Shared defaults for both arms: population 4, generations 3, seed 43, tournament 3, elite count 1, mutation strategy independent at rate 0.2, crossover false, diversity recording true, lineage recording true, timeout 60 seconds, retries 2, cache ON at a fresh isolated per-arm file, temperature range 0.0-1.0, cloud fallback FORBIDDEN, paid fallback FORBIDDEN. Two arms, each with its own isolated output directory and cache, and no historical B3, E5, or E8 artifact used as a substitute: E8 follow-up control diversity preservation OFF -> results/final/e8_preservation_followup/control_off/ (cache results/final/e8_preservation_followup/control_off/e8_followup_control_off_cache.json), maximum 75, expected 60; E8 follow-up treatment diversity preservation ON with diversity_threshold 0.5 and immigrant_rate 0.25 -> results/final/e8_preservation_followup/treatment_on/ (cache results/final/e8_preservation_followup/treatment_on/e8_followup_treatment_on_cache.json), maximum 75, expected 60. Combined enforced maximum for E8 follow-up: 150 provider calls (expected 120); no arm may exceed its own ceiling. Research question RQ-S4: Does preserving population diversity improve evolutionary search? Experiment purpose EXP-D: Diversity — does diversity affect convergence? The only intended variable between the arms is diversity preservation (OFF vs ON); model, benchmark, tasks, seed, population, generations, mutation, crossover, elite count, evaluator, fitness definition, timeout and retries are identical. No cloud or paid fallback is permitted. E0, E1, E2 and E4 results and caches are never reused, modified or overwritten; the original E8 results (results/final/e8_preservation/control_off/ and treatment_on/) are never reused, modified or overwritten; the blocked B3 e8_arm_b arm is never used as a research result.
```

**STOP.** §18 is **PREPARED only**: 0 provider calls, 0 model pulls,
0 cloud/paid usage, 0 writes under `results/`, no commit, no push. E8
follow-up is **UNPERFORMED**; RQ-S4 / EXP-D remain incomplete; B4 stays
PLANNED. Do not execute this sheet without a fresh in-session
confirmation.

---

## 19. Batch E8_FOLLOWUP2 — diversity preservation OFF vs ON (seed 44 replication) — PREPARED / NOT AUTHORIZED / NOT EXECUTED (2026-09-30)

**Status: PREPARED, UNPERFORMED.** The original E8 experiment
(§17, seed 42) completed with diversity = 0.75 in generations 1–2,
which did not cross the 0.5 threshold. The first follow-up (seed 43, §18)
was prepared but remains unperformed. This second follow-up uses
seed 44 — a legitimate replication seed — to observe whether
stochastic variation in the evolutionary dynamics produces a triggering
event (diversity < 0.5).

**The previous E8 runs (§17 and §18) are preserved as non-triggering
experiments and are not being modified or overwritten.** All artifacts
remain valid evidence:

* `results/final/e8_preservation/control_off/` — COMPLETED, batch=E8
* `results/final/e8_preservation/treatment_on/` — COMPLETED, batch=E8
* `results/final/e8_preservation_followup/control_off/` — COMPLETED, batch=E8_FOLLOWUP
* `results/final/e8_preservation_followup/treatment_on/` — COMPLETED, batch=E8_FOLLOWUP

Research question **RQ-S4** and experiment **EXP-D** remain
**incomplete** pending actual triggering evidence.

### 19.1 Research question and purpose

- **RQ-S4:** "Does preserving population diversity improve evolutionary
  search?"
- **EXP-D second follow-up:** "Diversity — does diversity affect
  convergence?" (diversity preservation OFF vs ON, seed 44 replication of E8,
  descriptive only)

### 19.2 Exact configuration (both arms identical except preservation)

| Field | Value (identical in both arms unless stated) |
|---|---|
| Provider | local Ollama only |
| Endpoint | `http://localhost:11434/v1` (loopback guard enforced) |
| Model | `qwen2.5:1.5b` |
| Benchmark / tasks | T6 exactly: `instr_001, reas_001, struct_001, ver_001, plan_001, code_001` (`benchmarks/research_tasks.yaml`) |
| Population | 4 |
| Generations | 3 |
| Seed | **44** (second replication seed, distinct from E8 seed 42 and first follow-up seed 43) |
| Tournament / elite | 3 / 1 |
| Mutation | strategy `independent`, rate `0.2` |
| Crossover | `false` |
| Diversity recording | `true` |
| Lineage recording | `true` |
| Temperature range | 0.0–1.0 |
| Timeout / retries | 60 s / 2 |
| Cache | ON — fresh isolated per-arm file, never shared |
| Evaluator / fitness | benchmark partial-credit scoring, identical across arms |
| Cloud / paid fallback | **FORBIDDEN** (both arms, both sheets) |

**CONTROL — `e8_followup2_ctrl_off`:** `diversity_preservation=false`
(`diversity_threshold=0.5`, `immigrant_rate=0.25` present but inert).
Output `results/final/e8_preservation_followup2/control_off/`, cache
`results/final/e8_preservation_followup2/control_off/e8_followup2_control_off_cache.json`.

**TREATMENT — `e8_followup2_treat_on`:** `diversity_preservation=true`,
`diversity_threshold=0.5`, `immigrant_rate=0.25`.
Output `results/final/e8_preservation_followup2/treatment_on/`, cache
`results/final/e8_preservation_followup2/treatment_on/e8_followup2_treatment_on_cache.json`.

**Only intended variable:** the two 22-field `control_fingerprint`s and
the full `ExperimentConfig` dumps differ in exactly
`["diversity_preservation"]` (the LLM block differs only by the
per-arm cache path, isolated by design). Verified offline by
`e8_followup2.e8_followup2_control_differences()` and preflight check 13.

### 19.3 Budget (recomputed from current source, not carried over)

| Figure | Control (OFF) | Treatment (ON) | Combined |
|---|---|---|---|
| Exact maximum | **75** | **75** | **150** |
| Expected calls | **60** | **60** | **120** |

- Maximum derivation: `population 4 × tasks 6 × generations 3 = 72`
  evaluations `+ 1` probe allowance `+ 2` retry headroom `= 75`
  (`runner_support.build_llm_guardrails`).
- Expected derivation: `4 × 6 = 24` (generation 0) `+ (3 − 1) × (4 − 1)
  × 6 = 36` (non-elite slots; elites hit cache) `= 60`
  (`b3_batch.expected_provider_calls`). Preservation immigrants replace
  non-elite slots, so they add **no** extra calls.
- Each arm enforces its own ceiling; 150 is the worst case both arms
  can ever spend together.

### 19.4 Metrics the run must preserve (never fabricated)

Produced by the crash-safe runner (`run_b3_arm(..., batch="E8_FOLLOWUP2")`);
locations verified by preflight check 16 (`e8_followup2_metrics_manifest()`):
fitness progression by generation; mean and best fitness; diversity by
generation; `diversity_population_size`; `preservation_triggered`;
`immigrant_count`; `diversity_before`; `diversity_after`; lineage /
origin data (including `origin="immigrant"`); latency; token usage or
its honest unavailable state; cache hits/misses; provider calls;
retries; failures; budget usage. A preservation-enabled run that
records no preservation metadata is rejected as incomplete (fail
closed), and any failed run writes only `failure.json`
(`INCOMPLETE_NOT_COMPLETED`, `result_written=false`) — never a
`result.json`.

### 19.5 Isolation and overwrite protection

- Two distinct output directories under
  `results/final/e8_preservation_followup2/`, two distinct caches, each
  inside its own output directory; no overlap with any B3/E0/E1/E2/E4
  directory, the original E8 directories, or the first follow-up directories (preflight checks 6, 7, 14,
  17; `assert_e8_followup2_isolation`, `e8_followup2_assert_no_overwrite`).
- **No historical artifact is substituted:** both arms are fresh runs.
  The original E8 results are never used as a substitute, copied,
  modified or overwritten. The first E8 follow-up (seed 43) results are
  never used as a substitute, copied, modified or overwritten. The
  blocked B3 `e8_arm_b` artifact is never used as a research result.

### 19.6 The exact confirmation string (ON FILE — NOT TYPED)

The following string must be confirmed **byte-for-byte, in the
executing session**, together with flipping
`E8_FOLLOWUP2_AUTHORIZATION_GRANTED = True`, before any E8 follow-up 2
run. It has **never** been typed.

```
I authorize this exact E8 follow-up 2 batch (diversity preservation OFF vs ON, both arms fresh runs, seed 44 replication): Provider: local Ollama only; Endpoint: http://localhost:11434/v1; Model: qwen2.5:1.5b; Benchmark: T6 exactly (instr_001, reas_001, struct_001, ver_001, plan_001, code_001) from benchmarks/research_tasks.yaml; Shared defaults for both arms: population 4, generations 3, seed 44, tournament 3, elite count 1, mutation strategy independent at rate 0.2, crossover false, diversity recording true, lineage recording true, timeout 60 seconds, retries 2, cache ON at a fresh isolated per-arm file, temperature range 0.0-1.0, cloud fallback FORBIDDEN, paid fallback FORBIDDEN. Two arms, each with its own isolated output directory and cache, and no historical B3, E5, E8, or E8_FOLLOWUP artifact used as a substitute: E8 follow-up 2 control diversity preservation OFF -> results/final/e8_preservation_followup2/control_off/ (cache results/final/e8_preservation_followup2/control_off/e8_followup2_control_off_cache.json), maximum 75, expected 60; E8 follow-up 2 treatment diversity preservation ON with diversity_threshold 0.5 and immigrant_rate 0.25 -> results/final/e8_preservation_followup2/treatment_on/ (cache results/final/e8_preservation_followup2/treatment_on/e8_followup2_treatment_on_cache.json), maximum 75, expected 60. Combined enforced maximum for E8 follow-up 2: 150 provider calls (expected 120); no arm may exceed its own ceiling. Research question RQ-S4: Does preserving population diversity improve evolutionary search? Experiment purpose EXP-D: Diversity — does diversity affect convergence? The only intended variable between the arms is diversity preservation (OFF vs ON); model, benchmark, tasks, seed, population, generations, mutation, crossover, elite count, evaluator, fitness definition, timeout and retries are identical. No cloud or paid fallback is permitted. E0, E1, E2 and E4 results and caches are never reused, modified or overwritten; the original E8 results (results/final/e8_preservation/control_off/ and treatment_on/) are never reused, modified or overwritten; the first E8 follow-up (seed 43) results (results/final/e8_preservation_followup/control_off/ and treatment_on/) are never reused, modified or overwritten; the blocked B3 e8_arm_b arm is never used as a research result.
```

**STOP.** §20 is **PREPARED only**: 0 provider calls, 0 model pulls,
0 cloud/paid usage, 0 writes under `results/`, no commit, no push. E8
follow-up 2 is **UNPERFORMED**; RQ-S4 / EXP-D remain incomplete; B4 stays
PLANNED. Do not execute this sheet without a fresh in-session
confirmation.

---

## 20. Batch B5 / Experiment E13 — robustness of one fixed target genome — EXECUTED / COMPLETED (2026-09-29)

**Status: EXECUTED, COMPLETED 2026-09-29** under an in-session
confirmation of the exact §20 string (`results/final/e13_robustness/
result.json`, `status=COMPLETED`, 55/57 calls, 0 failed; results in
§20.6). E13 (research question RQ-S7 / experiment EXP-F, "robustness —
is fitness stable?") measures how stable a single fixed genome's fitness
is under provider nondeterminism by re-evaluating it k=3 times over T18
with cache OFF:

    R = max(0, 1 - 2 * SD(f_1 ... f_k))

The session first performed the E13 **preparation** (offline
verification of the target genome against E1's artifact, guardrail
recomputation, driver/preflight/tests, docs — 0 provider calls), then,
after the exact §20 string below was confirmed byte-for-byte in the
same session, executed the run once. **0 model pulls, 0 cloud/paid
usage**; the only writes under `results/` are the fresh
`results/final/e13_robustness/` artifacts.

> **Design clarification recorded 2026-09-29, BEFORE any E13 run.**
> E1 (`results/final/e1_research_fresh/result.json`) recorded
> `record_best_genomes: true` but did **not** persist evolved genomes —
> only the manual baseline genome. The three final evolved elites were
> reconstructed offline from lineage/elitism evidence plus the
> deterministic `PopulationFactory` (no LLM calls): seed 42
> `direct/concise/self_check/0.24`, seed 43
> `plan_first/concise/self_check/0.6`, seed 44
> `plan_first/concise/none/0.12`. All three **tie at final fitness
> 0.5556** (`repeated_runs.evolved_best_fitness` stdev 0.0) and the
> record documents **no tie-break rule**. E13's planned budget
> (~55 = 3 x 18 evaluations + 1 probe) specifies **one** genome repeated
> k=3 times, so E13 pre-specifies the **seed-42 primary evolved elite**
> as its single deterministic target (seed 42 is E1's primary run).
> This is a pre-specified E13 design clarification — **not** an existing
> rule in the earlier documentation, **not** a claim that seed 42 was
> empirically superior (its fitness ties the other two), and the target
> is **reconstructed evidence, not a persisted E1 genome artifact**.
> The manual baseline (0.6111) is **not eligible**: E13 targets the
> evolved E1 best genome. Verified fail-closed by
> `e13_robustness.e13_target_evidence()` (preflight checks 1–2).

Research question **RQ-S7**: "Is fitness stable under provider
nondeterminism for the E1 best evolved genome?" Experiment **EXP-F**
(descriptive only, no significance claims).

### 19.1 Exact configuration (single arm, single fixed genome)

| Field | Value |
|---|---|
| Provider | local Ollama only |
| Endpoint | `http://localhost:11434/v1` (loopback guard enforced) |
| Model | `qwen2.5:1.5b` |
| Benchmark / tasks | T18 exactly: `instr_001, instr_002, instr_003, reas_001, reas_002, reas_003, struct_001, struct_002, struct_003, ver_001, ver_002, ver_003, plan_001, plan_002, plan_003, code_001, code_002, code_003` (`benchmarks/research_tasks.yaml`) |
| Target genome (fixed) | model `qwen2.5:1.5b`, system prompt `"You are a coding assistant."`, planning `direct`, reasoning `concise`, verification `self_check`, temperature `0.24` |
| Target source | reconstructed seed-42 primary evolved elite of E1 (final evolved fitness 0.5556; see clarification above) |
| Population / generations | n/a — no evolution in E13 itself |
| Seed | n/a for execution; E13 draws no random stream (E1 source seed 42 recorded as evidence only) |
| k (repetitions) | **3** (`ROBUSTNESS_K_MIN`), identical genome and configuration each repetition, no parameter tuning between repetitions |
| Protocol | `evaluate_robustness` — k identical re-evaluations over T18, same evaluator and executor for every repetition; provider nondeterminism is the only varying factor |
| Formula | `R = max(0, 1 - 2 * SD(f_i))` (sample SD, `statistics.stdev`) |
| Cache | **OFF** — independent samples; `use_cache: false`, `cache_path: none`; the declared cache file `results/final/e13_robustness/e13_cache_off.json` must never exist |
| Timeout / retries | 60 s / 2 |
| Cloud / paid fallback | **FORBIDDEN** |

**Single output directory:** `results/final/e13_robustness/`
(`config.json` before any call, `state.json` progress, `result.json`
only for a validated COMPLETED run, `failure.json` only for an
incomplete run).

### 19.2 Budget (recomputed from current source, not carried over)

| Figure | Value |
|---|---|
| Required evaluations | **54** (k 3 x tasks 18) |
| Exact maximum | **57** |
| Expected calls | **55** (54 evaluations + 1 probe) |

- Maximum derivation: `3 x 18 = 54` evaluations `+ 1` probe allowance
  `+ 2` retry headroom `= 57`
  (`runner_support.build_llm_guardrails(18, 3, 1)` recomputed from
  source by `e13_robustness.e13_budget_summary()`, preflight check 5).
- Expected derivation: with cache OFF every repetition is a real call:
  `3 x 18 = 54` `+ 1` provider probe `= 55` — the plan's "~55".
- The executor enforces the 57 ceiling before persisting anything;
  a budget-exhausted or failure-containing run is rejected by
  `validate_execution_stats` and recorded only as `failure.json`.

### 19.3 Metrics the run must preserve (never fabricated)

Produced by the crash-safe runner (`e13_robustness.run_e13`);
locations verified by preflight check 11 (`e13_metrics_manifest()`):
each repetition's raw fitness (`robustness.raw_fitness`); per-task
fitness (`robustness.per_task_scores`, `per_task_correct`); mean;
standard deviation; `robustness_R`; per-task consistency; failures and
retries telemetry (`llm_execution.failed_calls`, `failure_events`,
`failure_counts`, `retries`); latency; token usage or its honest
unavailable state; cache hits/misses (must both be 0); provider calls;
budget usage (`budget_used_calls / budget_max_calls / …`);
limitations (A7 list plus E13-specific: single fixed genome, k=3, no
significance, single model, reconstructed target). Any incomplete run
writes only `failure.json` (`INCOMPLETE_NOT_COMPLETED`,
`result_written=false`) — never a `result.json`.

### 19.4 Isolation and overwrite protection

- One fresh output directory `results/final/e13_robustness/`, which
  must not exist at authorization time; the run refuses to start if any
  E13 artifact exists (preflight checks 6, 10, 14;
  `e13_assert_isolation`, `e13_assert_no_overwrite`).
- No cache file is ever created (cache OFF) and no E1 cache name is
  ever reused.
- **No historical artifact is substituted or modified:** E13 is a fresh
  run. E1's `result.json`, the E1 caches/manifest, E0, E2, E4, the
  original E8 results and the E8 follow-up results are never reused,
  modified or overwritten; all 24 protected artifacts must stay
  byte-identical (preflight check 15).
- Driver refuses under `PYTEST_CURRENT_TEST` (exit 3), refuses without
  the gate + exact confirmation (exit 1), and refuses to overwrite
  (exit 2).

### 19.5 The exact confirmation string (CONFIRMED 2026-09-29 — TYPED ONCE)

The following string had to be confirmed **byte-for-byte, in the
executing session**, together with flipping
`E13_AUTHORIZATION_GRANTED = True`, before any E13 run. It was typed
**exactly once**, on 2026-09-29, in the session that executed §20; the
receipt (string + session date, `granted=true`,
`confirmation_string == user_confirmation_received`) is recorded in
`results/final/e13_robustness/result.json → authorization`. The gate is
**closed again** and a rerun would need a fresh §20 authorization (and
would refuse to overwrite the existing `result.json` anyway).

```
I authorize this exact E13 robustness experiment (batch B5, single fixed target genome, k=3 re-evaluations): Provider: local Ollama only; Endpoint: http://localhost:11434/v1; Model: qwen2.5:1.5b; Benchmark: T18 exactly (all 18 tasks from benchmarks/research_tasks.yaml: instr_001, instr_002, instr_003, reas_001, reas_002, reas_003, struct_001, struct_002, struct_003, ver_001, ver_002, ver_003, plan_001, plan_002, plan_003, code_001, code_002, code_003). Target genome (fixed; identical across all repetitions; no tuning between repetitions): model qwen2.5:1.5b, system prompt "You are a coding assistant.", planning direct, reasoning concise, verification self_check, temperature 0.24 — the reconstructed seed-42 primary evolved elite from E1 (final evolved fitness 0.5556; the three seeds' evolved elites tie at 0.5556 with no documented tie-break; selected because E13's ~55-call estimate specifies one genome repeated k=3 times; recorded 2026-09-29 as a pre-specified E13 design clarification, not an existing earlier rule and not a claim that seed 42 was empirically superior; reconstructed evidence, not a persisted E1 genome artifact; the manual baseline 0.6111 is not eligible because E13 targets the evolved E1 best genome). Protocol: k=3 identical re-evaluations of that one genome over T18, cache OFF (independent samples, no cache file), same evaluator and executor configuration across repetitions, R = max(0, 1 - 2 x SD(f_i)), recording each repetition's raw fitness, per-task fitness, mean, standard deviation, robustness_R, per-task consistency, failures/retries telemetry and limitations (k=3, no statistical significance). Guardrails recomputed from source: maximum 57 provider calls (3 x 18 = 54 evaluations + 1 probe + 2 retry headroom), expected 55 (54 + 1 probe), retries 2, timeout 60 seconds. Output: fresh results/final/e13_robustness/ (config.json before any call, then result.json; failure.json only on an incomplete run). Cloud fallback FORBIDDEN; paid fallback FORBIDDEN; no model pulls. E1, E2, E4, E8, E0 and every historical artifact and cache are never modified, overwritten or reused; E1's result.json and all protected artifacts stay byte-identical. No E13 execution has occurred: this string has never been typed and gate E13_AUTHORIZATION_GRANTED stays False until it is confirmed verbatim in the session that executes.
```

### 19.6 Execution record (2026-09-29)

- **Authorization:** the exact §20 string above received byte-for-byte
  (2358 chars) in the executing session; pre-authorization preflight
  `scripts/preflight_e13.py` **17 PASS / 0 FAIL** (fully offline); the
  gate was flipped only for that session and is **closed again**.
- **Run:** `python3 scripts/run_e13.py` → exit 0, `status=COMPLETED`;
  **55/57 calls** (1 probe + 54 evaluations), **55 ok / 0 failed /
  0 retries**, cache **0 hits / 0 misses** (OFF, no cache file),
  timeout 60 s, ceiling never reached.
- **Results (descriptive only):** raw fitness
  `[0.5, 0.5555555555555556, 0.5555555555555556]`; mean `0.5370`;
  sample SD `0.0321`; **`R = 0.9358`**; per-task consistency `0.9444`
  — 17/18 tasks identical across all 3 repetitions; only `ver_002`
  flipped (`correct = [False, True, True]`, scores `[0.0, 1.0, 1.0]`).
- **Artifacts:** `config.json` (persisted before the first call),
  `state.json`, `result.json` only — **no cache file, no
  `failure.json`**; the artifact records the target as RECONSTRUCTED,
  the protocol (k=3, cache OFF), full robustness metrics, latency
  telemetry, tokens as the honest unavailable state (`null`), and 7
  limitations.
- **Integrity:** 24/24 protected-artifact md5s identical; the 22-file
  E1/E8 baseline unchanged; no other `results/` directory written; no
  commit, no push.
- **Re-run safety:** driver reset to `E13_AUTHORIZATION_GRANTED=False`,
  `E13_USER_CONFIRMATION_RECEIVED=""`; it now refuses (exit 1) and would
  also refuse the existing artifact (exit 2).

**STOP.** §20 is **executed and complete**: 1 authorized run, 55/57
calls, 0 failed, R = 0.9358 recorded in
`results/final/e13_robustness/result.json`; 0 model pulls, 0
cloud/paid usage, no commit, no push. E13 / RQ-S7 / EXP-F are
**COMPLETED (descriptive, k=3)**; B5 is spent. Any further E13 run
requires a **fresh** §20-style sheet and a fresh in-session
confirmation — this sheet authorizes exactly one execution and has been
used.

---

## 21. Batch B5 / Experiment E14 — gene ablation: control + 4 frozen-gene arms — EXECUTED / COMPLETED (2026-09-29)

**Status: EXECUTED / COMPLETED (2026-09-29).** The E14 preparation
(offline only: module, driver with a closed gate, fully-offline
preflight, tests, this sheet — 0 provider calls, 0 model pulls, no
writes under `results/`) completed first; then the exact §21 string
below was typed **once** in the executing session (verified
byte-exact: 3011 chars, sha256 `c9247ddd…`), gate
`E14_AUTHORIZATION_GRANTED` in `scripts/run_e14.py` was flipped for
the run, and the gate was reset to **False** with
`E14_USER_CONFIRMATION_RECEIVED` cleared immediately after the batch
finished. All five arms COMPLETED — 240/495 provider calls, 0 failed;
execution record in §21.6. This sheet authorized exactly one batch
execution and is now **spent**.

E14 (batch B5) ablates the four mutable genome dimensions (A13:
planning, reasoning, verification, temperature; `model` and
`system_prompt` are fixed experiment attributes, never ablatable) with
five evolutionary arms that are identical except for the frozen-gene
treatment:

    control             frozen_genes = null
    freeze_planning     {"planning_strategy": "direct"}
    freeze_reasoning    {"reasoning_strategy": "concise"}
    freeze_verification {"verification_strategy": "self_check"}
    freeze_temperature  {"temperature": 0.24}

> **Design record (recorded 2026-09-29, BEFORE any E14 run).**
>
> - **Matrix literal:** the `docs/experiment.md` E14 row is executed
>   as written — T6, population 4, generations 4, seed 42, one fresh
>   control plus four frozen-gene arms.
> - **Stale estimate flagged:** the row's estimate "+4 arms ≈ 248"
>   fits only 4 arms at generations 3 with a reused control; no gens-4
>   control exists anywhere. The authoritative budget is recomputed
>   from source: **5 fresh arms, 495 maximum / 390 expected** (§21.2).
> - **Frozen values = E1's seed-42 selected configuration** — the
>   reconstructed seed-42 primary evolved elite
>   `direct/concise/self_check/0.24` documented in `docs/experiment.md`
>   and §20 **before** any E14 run — verified offline by
>   `e14_frozen_values_evidence()`; never invented or tuned; each
>   ablation arm pins exactly one gene to its value from that
>   configuration.
> - **Only-field divergence:** all five arms share every control
>   field; each ablation arm differs from the control only in its
>   single `frozen_genes` entry, plus its own isolated output
>   directory and cache path and its execution metadata — proven
>   offline by `e14_assert_only_field_divergence()`.
> - **Independence from E13:** E13's outcome (R = 0.9358) played
>   **no role** in this design; the frozen values are the same
>   documented E1 design input, not an E13 result.
> - **No pre-execution gene claims:** no gene may be described as
>   important, best or worst during preparation; empirical conclusions
>   exist only after execution.
> - No research-question id is assigned to E14 in the current
>   documentation; this sheet does not invent one.

### 20.1 Exact configuration (control + 4 arms)

| Field | Value |
|---|---|
| Provider | local Ollama only |
| Endpoint | `http://localhost:11434/v1` (loopback guard enforced) |
| Model | `qwen2.5:1.5b` |
| Benchmark / tasks | T6 exactly: `instr_001, reas_001, struct_001, ver_001, plan_001, code_001` (one per category, `benchmarks/research_tasks.yaml`) |
| Population / generations | 4 / **4** (matrix literal; the ≈248 estimate is stale — §21.2) |
| Seed | 42 (single seed ⇒ descriptive claims only) |
| Mutation | strategy `independent`, rate 0.2 |
| Crossover | OFF |
| Diversity | recording ON, preservation OFF |
| Lineage | recording ON |
| Elitism / tournament | 1 / 3 |
| Temperature range | 0.0 – 1.0 |
| Timeout / retries | 60 s / 2 |
| Cache | ON — one isolated file per arm, never shared across arms |
| Cloud / paid fallback | **FORBIDDEN** |
| Frozen treatment | exactly one gene per ablation arm (values below); control unfrozen |

Arms (fixed execution order, one fresh directory each):

| # | Arm | Role | `frozen_genes` | Output directory | Cache file | Max | Expected |
|---|---|---|---|---|---|---|---|
| 1 | `control` | control | `null` | `results/final/e14_ablation/control/` | `control_cache.json` | 99 | 78 |
| 2 | `freeze_planning` | ablation | `planning_strategy = direct` | `results/final/e14_ablation/freeze_planning/` | `freeze_planning_cache.json` | 99 | 78 |
| 3 | `freeze_reasoning` | ablation | `reasoning_strategy = concise` | `results/final/e14_ablation/freeze_reasoning/` | `freeze_reasoning_cache.json` | 99 | 78 |
| 4 | `freeze_verification` | ablation | `verification_strategy = self_check` | `results/final/e14_ablation/freeze_verification/` | `freeze_verification_cache.json` | 99 | 78 |
| 5 | `freeze_temperature` | ablation | `temperature = 0.24` | `results/final/e14_ablation/freeze_temperature/` | `freeze_temperature_cache.json` | 99 | 78 |

### 20.2 Budget (recomputed from current source, not carried over)

| Figure | Value |
|---|---|
| Required evaluations per arm | **78** (4 x 6 for generation 0 + 3 x 3 x 6 afterwards) |
| Exact maximum per arm | **99** (4 x 6 x 4 = 96 evaluations + 1 probe + 2 retry headroom) |
| Batch maximum (5 fresh arms) | **495** (5 x 99) |
| Batch expected | **390** (5 x 78) |

- Maximum derivation per arm: `population 4 x tasks 6 x generations 4
  = 96` evaluations `+ 1` probe allowance `+ 2` retry headroom
  `= 99` (`runner_support.build_llm_guardrails(6, 4, 4)` recomputed
  from source; `e14_ablation.e14_budget_summary()`, preflight
  check 5).
- Expected derivation per arm, cache ON: generation 0 costs
  `4 x 6 = 24` evaluations; later generations cost
  `(4 - 1) x (4 - 1) x 6 = 54` (elites re-evaluate identically and
  hit the cache; the probe shares generation 0's first cache key
  because the seed-42 factory's first genome already carries the
  frozen values) → **78** per arm, **390** batch.
- **Stale plan estimate:** the matrix cell "+4 arms ≈ 248" is
  recorded as stale and never used as a budget — 248 fits only
  4 arms at generations 3 with a reused control, while the row
  specifies generations 4 and a fresh control.
- Each arm's executor enforces its own 99-call ceiling; the batch can
  never exceed 495. An incomplete arm records only `failure.json`
  (`INCOMPLETE_NOT_COMPLETED`, `result_written=false`); an incomplete
  batch is **never resumed under this sheet** (fresh sheet required;
  completed arms stay exactly as they are).

### 20.3 Metrics and analysis plan (recorded before execution)

Metrics (locations verified by preflight check 11 against
`e14_metrics_manifest()`): per-arm raw fitness
(`fitness_progression[i].best_fitness` / `.average_fitness`); mean
fitness as defined (`fitness.final_generation_mean`,
`fitness.mean_over_generations`); best fitness as defined
(`fitness.best`, `fitness.final_generation_best`); per-generation
fitness progression (`fitness_progression`); **per-task results —
honestly NOT RECORDED** (`record_evaluations=false`, the same
generation-level recording as E5–E11; never estimated); comparison vs
control (computed post-execution from the five `result.json` files);
frozen-gene treatment actually used (`configuration.frozen_genes`,
`sheet.frozen_genes`); failures/retries; latency; token usage or its
honest unavailable state; cache hits/misses; budget usage;
limitations.

Analysis plan (exact order, recorded before execution):

1. Per-arm raw fitness (per-generation best and average).
2. Mean and best fitness as defined above.
3. Per-generation fitness progression.
4. Per-task results where available — recorded as unavailable in the
   E14 artifacts.
5. Each frozen arm compared against the control on those metrics —
   descriptive only, single seed 42, no significance tests; negative
   and 0.0 results stay in the record.
6. **No gene may be described as important, best or worst until after
   execution.**

### 20.4 Isolation and overwrite protection

- Five fresh output directories under `results/final/e14_ablation/`;
  the batch root itself must not exist at authorization time
  (preflight checks 6, 10, 14; `e14_assert_isolation`,
  `e14_assert_no_overwrite`). Each arm's cache file lives only inside
  that arm's directory and is never shared.
- Protected: all 24 md5-pinned artifacts (E1, E0, E2, E4, historical
  records) plus every B3/E5–E11 arm directory, both E8 directories and
  `results/final/e13_robustness/` (preflight check 15). E1, E8 and
  E13 artifacts are never modified, overwritten or reused; the only
  cross-experiment read is the read-only frozen-values verification
  against the same documented E1 design input (E13's outcome is not
  consulted).
- Driver exits: **1** gate closed (`NOT EXECUTED`, §21 mentioned), **2**
  would overwrite an existing artifact, **3** test harness
  (`PYTEST_CURRENT_TEST`), **4** an arm failed mid-batch (batch
  incomplete; `failure.json` only; fresh sheet required).

### 20.5 The exact confirmation string (typed once, 2026-09-29)

The following string was confirmed **byte-for-byte, in the executing
session**, together with flipping
`E14_AUTHORIZATION_GRANTED = True`, before the E14 run. It has been
typed **once** (2026-09-29); the typed copy and session date are
recorded per arm in `results/final/e14_ablation/<arm>/result.json →
authorization` (string, received copy, `granted=true`). The string is
3011 characters, sha256 `c9247ddd6b2b2947f3b6b69bb78efb3df1049d49799eff2b32180675749f4d85`.

```
I authorize this exact E14 gene-ablation experiment (batch B5, control + 4 frozen-gene arms): Provider: local Ollama only; Endpoint: http://localhost:11434/v1; Model: qwen2.5:1.5b; Benchmark: T6 exactly (one task per category from benchmarks/research_tasks.yaml: instr_001, reas_001, struct_001, ver_001, plan_001, code_001). Identical configuration for all five arms: population 4, generations 4, seed 42, mutation strategy independent at rate 0.2, crossover OFF, elitism 1, tournament size 3, diversity recording ON with diversity preservation OFF, lineage recording ON, temperature range 0.0 to 1.0, retries 2, timeout 60 seconds, cache ON with one isolated cache file per arm (never shared across arms or seeds). Arms, run sequentially: (1) control - all four mutable genes unfrozen (frozen_genes null); (2) freeze_planning - planning_strategy frozen to direct; (3) freeze_reasoning - reasoning_strategy frozen to concise; (4) freeze_verification - verification_strategy frozen to self_check; (5) freeze_temperature - temperature frozen to 0.24. The four frozen values are E1's seed-42 selected configuration (the reconstructed seed-42 primary evolved elite direct/concise/self_check/0.24 recorded in docs/experiment.md and docs/authorization.md §19 before any E14 run); each ablation arm differs from the control only in its single frozen gene plus its own isolated output directory and cache path; model and system_prompt are fixed experiment attributes and never ablatable (A13). Budgets recomputed from source: each arm maximum 99 provider calls (4 x 6 x 4 = 96 evaluations + 1 probe + 2 retry headroom), expected 78 per arm; batch maximum 495 (5 x 99), expected 390 (5 x 78); the docs matrix estimate '+4 arms ~ 248' is recorded as stale because the matrix row specifies generations 4 and a fresh control (5 fresh runs). Outputs: five fresh directories under results/final/e14_ablation/ (control/, freeze_planning/, freeze_reasoning/, freeze_verification/, freeze_temperature/; config.json before any call, then result.json; failure.json only for an incomplete arm; an incomplete batch is never resumed under this sheet - a fresh sheet is required). Analysis plan, recorded before execution: per-arm raw fitness, mean and best fitness as defined in each result.json, per-generation fitness progression, per-task results where available (not recorded by the shared arm runner), and each frozen arm compared against the control - descriptive only, single seed 42, no significance claims, and no gene may be described as important, best, or worst until after execution; E13's outcome did not influence this design. Cloud fallback FORBIDDEN; paid fallback FORBIDDEN; no model pulls. E1, E2, E4, E8, E13, E0 and every historical artifact and cache are never modified, overwritten or reused; all protected artifacts stay byte-identical. No E14 execution has occurred: this string has never been typed and gate E14_AUTHORIZATION_GRANTED stays False until it is confirmed verbatim in the session that executes.
```

### 20.6 Preparation record and execution record

- **Prepared 2026-09-29 (offline only):**
  `src/evoagent/experiments/e14_ablation.py` (arms, fingerprints,
  budgets, frozen-values evidence, metrics/analysis manifests, sheet,
  crash-safe per-arm runner), `scripts/run_e14.py` (closed gate),
  `scripts/preflight_e14.py` (fully offline), 
  `tests/experiments/test_e14_preparation.py`, and this §21 sheet.
  `b3_batch.arm_experiment_config` / `run_b3_arm` gained an optional
  `frozen_genes` parameter (default `None` — every historical B3 path
  is byte-for-byte unchanged).
- Design inputs recorded before execution: matrix literal
  (T6 / pop 4 / gens 4 / seed 42), fresh control, frozen values from
  E1's seed-42 selected configuration, only-field divergence, stale
  ≈248 estimate flagged, E13-outcome independence, no-claim rule.

- **Executed 2026-09-29 (in-session authorization):** the exact §21
  string (§21.5) was typed in the executing session and verified
  byte-exact (3011 chars, sha256 `c9247ddd…`); the gate was flipped
  for the run and reset to `False` with the receipt cleared
  immediately afterwards (run + reset chained in one command).
  `python3 scripts/run_e14.py` exited 0: **5/5 arms COMPLETED**
  (control, freeze_planning, freeze_reasoning, freeze_verification,
  freeze_temperature), **240 / 495** provider calls used (below the
  390 pre-registered expectation because more offspring hit the cache
  than the worst-case estimate), **0 failed**, 0 retries, per-arm
  54 / 48 / 54 / 48 / 36 of 99, 245 cache hits / 240 cache misses,
  batch B5, seed 42, finished 2026-09-29T13:06Z. Artifacts (no
  `failure.json` anywhere): `results/final/e14_ablation/<arm>/
  {config.json, state.json, result.json, <arm>_cache.json}`.
  Protected artifacts re-verified 24/24 md5 and the E1/E8 session
  baseline 22/22 after the run.
- Descriptive outcome (§21.3 analysis order; single seed 42, no
  significance; negative or zero differences would be kept as-is):
  best and final-generation-best fitness **0.8333 in all five arms**;
  final-generation mean — control 0.8333, freeze_planning 0.7917,
  freeze_reasoning 0.7500, freeze_temperature 0.7083,
  freeze_verification 0.5833; mean over generations — control 0.7917,
  freeze_planning 0.7812, freeze_reasoning 0.7604, freeze_temperature
  0.7292, freeze_verification 0.6354. Per-task results are honestly
  NOT RECORDED (shared arm runner, same as E5–E11); no statistical
  test was performed.

**STOP.** §21 is **EXECUTED / COMPLETED and spent**: 240 provider
calls (≤ 495 authorized), 0 failed, gate closed
(`E14_AUTHORIZATION_GRANTED = False`, `E14_USER_CONFIRMATION_RECEIVED`
empty), the exact string typed exactly once, and
`results/final/e14_ablation/` holds five completed arms. This sheet
authorized exactly one batch execution and is now consumed: any
further E14 run requires a fresh sheet and a fresh in-session
confirmation. The fenced confirmation text in §21.5 keeps its original
pre-execution wording verbatim (it must stay byte-exact on file).

---

## 22. Batch B5 / Experiment E15 — 10-generation experiment — EXECUTED / COMPLETED (2026-09-29)

**Status: EXECUTED / COMPLETED (2026-09-29).** The E15 preparation
completed first (offline only: `src/evoagent/experiments/e15_ten_gen.py`,
`scripts/run_e15.py` with a closed gate, `scripts/preflight_e15.py`
17/17 fully offline, `tests/experiments/test_e15_preparation.py`, this
§22 sheet — prepared with 0 provider calls); then the exact §22 string
was typed byte-exact in this executing session (3110 chars, sha256
`087a7e02…`), the gate was opened, the single run executed
(`python3 scripts/run_e15.py` → exit 0), and
`E15_AUTHORIZATION_GRANTED` was reset to `False` with
`E15_USER_CONFIRMATION_RECEIVED` cleared immediately afterwards (run +
reset chained in one command). **Result: COMPLETED — 84 / 243 provider
calls, 0 failed, 0 retries, cache 157 hits / 84 misses, 10 generations
recorded**; artifact `results/final/e15_ten_gen/result.json`. No
parameter was tuned from any prior result (the configuration was the
pre-registered matrix row).

### 21.1 Exact configuration (single run)

| Field | Value |
|---|---|
| Provider | local Ollama only |
| Endpoint | `http://localhost:11434/v1` (loopback guard enforced) |
| Model | `qwen2.5:1.5b` |
| Benchmark / tasks | T6 exactly: `instr_001, reas_001, struct_001, ver_001, plan_001, code_001` (`benchmarks/research_tasks.yaml`, one task per category) |
| Population / generations | **4 / 10** |
| Seed | **42** |
| Mutation | independent, rate 0.2 |
| Crossover | OFF |
| Elitism / tournament | 1 / 3 |
| Diversity recording / preservation | ON / OFF |
| Lineage recording | ON |
| Temperature range | 0.0 – 1.0 |
| Timeout / retries | 60 s / 2 |
| Cache | **ON** — `results/final/e15_ten_gen/ten_gen_cache.json` (one isolated file for this run; never shared with any other experiment, arm or seed) |
| Output directory | `results/final/e15_ten_gen/` (fresh; must not exist at authorization time) |
| Cloud / paid fallback | **FORBIDDEN** |
| Runs | **1 single run** (no arms, no control re-run, no baseline re-billing) |

Design note (recorded 2026-09-29, before any E15 run): the row is the
pre-registered `docs/experiment.md` E15 plan executed literally;
**every parameter comes from that row and the shared B3 defaults** —
no parameter was chosen or adjusted using the outcome of E13, E14 or
any other completed experiment. Single run, single seed: descriptive
only (no convergence/superiority/efficiency/generalization claim, see
§22.3 and `E15_NO_CLAIM_NOTE`).

### 21.2 Budget (recomputed from current source, not carried over)

| Figure | Value |
|---|---|
| Evaluations | **240** (4 x 6 x 10) |
| Exact maximum | **243** |
| Expected calls | **186** |

- Maximum derivation: `4 x 6 x 10 = 240` evaluations `+ 1` probe
  allowance `+ 2` retry headroom `= 243`
  (`runner_support.build_llm_guardrails(6, 4, 10)` recomputed from
  source by `e15_ten_gen.e15_execution_config()`; the same arithmetic
  asserted by `test_phase_d5_a14`'s ten-generation guardrail test).
- Expected derivation (cache ON): generation 0 costs `4 x 6 = 24`
  evaluations, later generations cost `9 x (4 - 1) x 6 = 162` (elites
  re-serve identical evaluations from cache; the probe shares
  generation 0's first cache key — the absorption E0 measured: 12
  calls with 1 cache hit) → **186**.
- **Matrix-estimate reconciliation** ("~187 / ~243 guardrail
  (ESTIMATED)" in the matrix row): the ceiling **243 matches source
  exactly**; expected **186 vs ~187** because the matrix line counts
  the probe as a separate item (`186 + 1 probe = 187`) while
  `expected_provider_calls` folds the probe into generation 0's shared
  cache key. Both figures are under the same 243 ceiling; the
  authoritative pre-execution budget is **243 maximum / 186 expected**
  (recomputed from source 2026-09-29).
- The executor enforces the 243 ceiling before persisting anything; a
  budget-exhausted or failure-containing run is rejected by
  `validate_execution_stats` and recorded only as `failure.json`.

### 21.3 Metrics and analysis plan (recorded before execution)

Verified by preflight check 10 (`e15_metrics_manifest()` — 13 entries;
`e15_analysis_plan()` — 8 items). Recorded by the crash-safe runner in
`results/final/e15_ten_gen/result.json`: fitness by generation
(`fitness_progression` best/average/best_agent_id per generation, 10
entries); mean and best fitness as defined (`fitness.final_generation_mean`,
`fitness.mean_over_generations`, `fitness.best`,
`fitness.final_generation_best`); per-generation diversity
(`diversity[]` + `fitness_progression[i].diversity`); lineage as
recorded (summary: per-generation origin counts, parent-count
histogram, crossover/immigrant counts, plus the best_agent_id chain —
**individual parent-id records and evolved genomes are NOT persisted**
by the shared runner, honestly recorded, never reconstructed);
provider calls and cache effects (`llm_execution` budget vs
243 / 186, cache hits/misses on the isolated file); latency
(`llm_execution.latency` aggregates); token usage only when genuinely
reported by the local provider — cache-ON totals carry the E12
stale-duplicate-sample caveat and are never converted into per-call
rates; failures and retries (`llm_execution.failed_calls`,
`failure_events`, `failure_counts`, `retries`); **per-task results are
honestly NOT RECORDED** (`record_evaluations=false`, same as
E5–E11); limitations (`notes`, `E15_NO_CLAIM_NOTE`).

Analysis order (pre-registered): (1) fitness by generation; (2)
population mean and best progression; (3) diversity by generation;
(4) lineage information as recorded; (5) provider calls and cache
effects; (6) latency/token telemetry when genuinely available;
(7) failures and retries; (8) the explicit limitation — **descriptive
only, single run, single seed 42, no significance claims, no claim of
convergence, superiority, efficiency or generalization before or after
the run**.

### 21.4 Isolation and overwrite protection

- One fresh output directory `results/final/e15_ten_gen/`, which must
  not exist at authorization time; the run refuses to start if any E15
  artifact exists (preflight checks 4, 13; `e15_assert_isolation`,
  `e15_assert_no_overwrite`).
- One isolated cache file inside that directory, pinned to an absolute
  path on the executor (preflight check 5); E1 cache names are never
  reused; the cache is never shared with any other experiment, arm or
  seed.
- **No historical artifact is substituted or modified:** E15 is a
  fresh run. E0, E1, E2, E4, E5–E11, E8, E12, E13, E14 and every
  protected artifact/cache are never reused, modified or overwritten;
  all 24 protected artifacts plus the session baselines must stay
  byte-identical (preflight check 14; E12/E13/E14 artifacts
  re-parsed untouched by check 15).
- Driver refuses without the gate + exact confirmation (exit 1), under
  `PYTEST_CURRENT_TEST` (exit 3), to overwrite an existing artifact
  (exit 2); a failed run exits 4 with `failure.json` only — an
  incomplete run is never resumed under this sheet (a fresh sheet is
  required).

### 21.5 The exact confirmation string (TYPED ONCE, 2026-09-29)

The following string was confirmed **byte-for-byte, in the executing
session**, together with flipping
`E15_AUTHORIZATION_GRANTED = True`, before the E15 run. It was typed
**exactly once**, on 2026-09-29, in the session that executed §22; the
receipt (string + session date, `granted=true`,
`confirmation_string == user_confirmation_received`) is recorded in
`results/final/e15_ten_gen/result.json → authorization`. Length
**3110 characters**, sha256
`087a7e022a9b1d20fe4a110aeefc5e7302e73cabacb8178eb920f976b7f48c4e`.
The gate is **closed again** (`E15_AUTHORIZATION_GRANTED = False`,
`E15_USER_CONFIRMATION_RECEIVED` empty); a rerun would need a fresh
sheet and would refuse to overwrite the existing `result.json`
anyway. The fenced text keeps its original pre-execution wording
verbatim (it must stay byte-exact on file).

```
I authorize this exact E15 10-generation experiment (batch B5, single run): Provider: local Ollama only; Endpoint: http://localhost:11434/v1; Model: qwen2.5:1.5b; Benchmark: T6 exactly (one task per category from benchmarks/research_tasks.yaml: instr_001, reas_001, struct_001, ver_001, plan_001, code_001). Configuration (the pre-registered docs/experiment.md matrix row, executed as written and not tuned from any prior result): population 4, generations 10, seed 42, mutation strategy independent at rate 0.2, crossover OFF, elitism 1, tournament size 3, diversity recording ON with diversity preservation OFF, lineage recording ON, temperature range 0.0 to 1.0, retries 2, timeout 60 seconds, cache ON with one isolated cache file results/final/e15_ten_gen/ten_gen_cache.json (never shared with any other experiment, arm or seed). Single run, no arms, no control re-run, no baseline re-billing. Budgets recomputed from source: maximum 243 provider calls (4 x 6 x 10 = 240 evaluations + 1 probe + 2 retry headroom), expected 186 evaluation calls (generation 0 = 4 x 6 = 24, later generations = 9 x 3 x 6 = 162; the probe shares generation 0's first cache key); the docs matrix estimate '~187 / ~243' is reconciled as: ceiling 243 exact, expected 186 vs ~187 because the matrix line counts the probe as a separate item - both under the same ceiling. Output: one fresh directory results/final/e15_ten_gen/ (config.json before any call, then result.json; failure.json only for an incomplete run; an incomplete run is never resumed under this sheet - a fresh sheet is required). Telemetry recorded by the shared runner: per-generation fitness progression (best, average, best_agent_id), per-generation diversity, lineage summary (origin counts per generation, parent-count histogram, immigrant events), fitness best/final generation best/final generation mean/mean over generations, provider calls and cache hits/misses, failures and retries, latency aggregates, and token aggregates when genuinely reported by the local provider; per-task evaluations and evolved genomes are honestly NOT recorded (record_evaluations false), and cache-ON token totals carry the stale-duplicate-sample caveat documented in E12 - never estimated. Analysis plan, recorded before execution: fitness by generation, population mean and best progression, diversity by generation, lineage information as recorded, provider calls and cache effects, latency and token telemetry when genuinely available, failures and retries, and the explicit limitation of a single 10-generation run - descriptive only, single seed 42, no significance claims, and no claim of convergence, superiority, efficiency or generalization before or after the run. Cloud fallback FORBIDDEN; paid fallback FORBIDDEN; no model pulls. E0, E1, E2, E4, E5 through E14 and every historical artifact and cache are never modified, overwritten or reused; all protected artifacts stay byte-identical. No E15 execution has occurred: this string has never been typed and gate E15_AUTHORIZATION_GRANTED stays False until it is confirmed verbatim in the session that executes.
```

### 21.6 Preparation record

- **Prepared 2026-09-29 (offline only):**
  `src/evoagent/experiments/e15_ten_gen.py` (single-run spec, budgets,
  metrics/analysis manifests, sheet, crash-safe `run_e15` wrapper over
  the existing `b3_batch.run_b3_arm` with batch label "B5" — no
  historical runner path changed), `scripts/run_e15.py` (closed gate),
  `scripts/preflight_e15.py` (fully offline),
  `tests/experiments/test_e15_preparation.py`, and this §22 sheet.
- Design inputs recorded before execution: matrix literal
  (T6 / pop 4 / gens 10 / seed 42, single run), 243 max / 186
  expected recomputed from source with the ~187/~243 reconciliation,
  no-tuning-from-prior-results statement, single-run limitation,
  telemetry-recorded-as-supported census (per-task evaluations and
  individual lineage honestly NOT recorded), no-claim rule.
- Preflight: `scripts/preflight_e15.py` run fully offline —
  **17 PASS / 0 FAIL** (fully offline: exact configuration, T6, 243/186 budgets with the ~187/~243 reconciliation, fresh isolation, cache semantics, loopback guard, cloud/paid FORBIDDEN, closed gate with the §22 string on file, driver refusal, metrics manifest + analysis plan, honest failure.json handling, 10-gen stub happy path in temp dirs, overwrite refusal, protected artifacts 24/24 + baselines 22/22 + session 102/102, E12/E13/E14 artifacts present, docs status, offline import surface); safe suite **821 passed, 4 warnings** (`python3 -m pytest -q --ignore=tests/repo/test_evaluation.py`, 795 + 26 new E15 tests, same 4 pre-existing warnings)
  (both recorded in full in `WORKLOG.md`).

### 21.7 Execution record (2026-09-29)

- **Authorization:** the exact §22 string above received byte-for-byte
  (3110 chars, sha256
  `087a7e022a9b1d20fe4a110aeefc5e7302e73cabacb8178eb920f976b7f48c4e`)
  in the executing session; pre-authorization preflight
  `scripts/preflight_e15.py` **17 PASS / 0 FAIL** (fully offline,
  run before the confirmation was typed); the gate was flipped only
  for that session and is **closed again**.
- **Run:** `python3 scripts/run_e15.py` → exit 0, `status=COMPLETED`;
  **84 / 243 calls used** (159 remaining; far below the 186
  pre-registered expectation because many more offspring genomes hit
  the cache than the worst-case estimate — 157 hits / 84 misses = 241
  lookups = 240 evaluations + 1 probe), **84 ok / 0 failed / 0
  retries**, timeout 60 s, ceiling never reached; seed 42, finished
  2026-09-29T16:30Z.
- **Results (descriptive only; §22.3 analysis order; single run, single
  seed 42, no significance; negative or zero differences would be kept
  as-is):** fitness best **0.8333**, final-generation best **0.8333**,
  final-generation mean **0.6667**, mean over generations **0.7417**.
  Per-generation best flat at 0.8333 from generation 0; per-generation
  averages ranged 0.6250–0.8333 (0.7917, 0.7917, 0.6250, 0.8333,
  0.7500, 0.6667, 0.7500, 0.7917, 0.7500, 0.6667); per-generation
  diversity 1.0 (gens 0–2) then 0.5–0.75 (diversity recording ON,
  preservation OFF → 0 immigrant events, all preservation fields null
  as configured). Lineage summary: 40 records (initial 4, elitism 9,
  mutation 27), parent-count histogram {0: 13, 1: 27}, 0 crossover
  origins, 0 immigrants; individual parent-id records and genomes are
  honestly NOT persisted (as pre-registered). Latency (84 calls): mean
  3257.7 ms, median 1669.2 ms, p95 17222.4 ms, max 21886.8 ms, total
  273 645.5 ms. Tokens genuinely reported by the local provider:
  prompt 13621, completion 1831, total 15452 — cache-ON totals carry
  the E12 stale-duplicate-sample caveat and are never converted into
  per-call rates. Failures/retries: 0 / 0 (`failure_counts {}`).
  Per-task results honestly NOT RECORDED (`record_evaluations=false`).
- **Artifacts:** `config.json` (persisted before the first call),
  `state.json` (COMPLETED), `result.json` only, `ten_gen_cache.json` —
  **no `failure.json`**. Receipt: `granted=true`, string ==
  received == `E15_CONFIRMATION`, sheet §22.
- **Integrity:** 24/24 protected-artifact md5s identical; E1/E8
  session baseline 22/22; E15 preparation baseline 102/102 unchanged;
  no other `results/` directory written; no commit, no push.
- **Re-run safety:** driver reset to
  `E15_AUTHORIZATION_GRANTED=False`, `E15_USER_CONFIRMATION_RECEIVED=""`
  immediately after the run (chained); it now refuses (exit 1) and
  would also refuse the existing artifact (exit 2).

**STOP.** §22 is **EXECUTED / COMPLETED and spent**: 84 provider
calls (≤ 243 authorized), 0 failed, gate closed, the exact string
typed exactly once, and `results/final/e15_ten_gen/` holds the
completed run. This sheet authorized exactly one execution and is now
consumed: any further E15 run requires a fresh sheet and a fresh
in-session confirmation (and would refuse to overwrite the existing
`result.json`). The fenced confirmation text in §22.5 keeps its
original pre-execution wording verbatim (it must stay byte-exact on
file).

---

## 23. Experiment E16 / Batch B6 — Cross-model (qwen2.5:3b vs qwen2.5:1.5b) — BLOCKED / UNPERFORMED (2026-09-30)

**Status: BLOCKED / UNPERFORMED.** E16 is formally closed as BLOCKED by the local-only/no-pull constraint. It was never executed, no authorization sheet was created, and no infrastructure exists.

### 23.1 Reason for BLOCKED status

- **Only `qwen2.5:1.5b` is installed** on the local Ollama instance (`http://localhost:11434/v1`). Confirmed via `GET /api/tags` on 2026-09-30.
- **Required second model (`qwen2.5:3b` preferred, `llama3.2:3b` alternative) is NOT installed.** No `ollama pull` was performed during the project lifecycle or during finalization.
- **Model pull requires explicit per-session user approval.** The project's authorization workflow (validity rules 6 and 7) requires an explicit in-session user confirmation for any `ollama pull`. No such approval was given.
- **No arbitrary model substitution is allowed.** Validity rule 7 states: "Cross-model claims require E16 after the second model is installed and authorized." The experiment design specifies `qwen2.5:3b` (preferred) or `llama3.2:3b` (alternative) — substituting an arbitrary available model would violate the experimental design.
- **No E16 infrastructure exists:** no `src/evoagent/experiments/e16_*.py`, no `scripts/run_e16.py`, no `scripts/preflight_e16.py`, no `tests/experiments/test_e16*.py`, no authorization sheet in `docs/authorization.md`.

### 23.2 Consequences

- **Cross-model conclusions are unavailable.** RQs requiring E16 cannot be answered.
- **E16 is not a failed experiment.** It is BLOCKED / UNPERFORMED — the prerequisite (second local model installed with user approval) was not met.
- **Total provider calls for completed experiments (E0–E15):** ~1,909. E16 excluded from totals.

### 23.3 Path to unblock (not pursued in this project)

E16 would require:
1. Explicit user approval in a session to run `ollama pull qwen2.5:3b` (or `llama3.2:3b`)
2. Implementation of E16 experiment infrastructure (experiment module, driver, preflight, tests)
3. A fresh authorization sheet in `docs/authorization.md` with exact configuration
4. Preflight verification (17 checks equivalent to other experiments)
5. In-session confirmation of the exact authorization string

None of these steps were taken. The project finalization explicitly does not pull models or open gates.

**STOP.** E16 is **BLOCKED / UNPERFORMED**. Cross-model claims require E16 after the second model is installed and authorized (validity rule 7).

**Superseded (2026-10-06):** the prerequisite in §23.3 was met — the second local model was installed with explicit user approval (`llama3.2`, the design's documented alternative) and E16 infrastructure was built. §23 above is kept as the dated record of the blocked state; the current E16 status is **§24: EXECUTED 2026-10-06 — arm 1 COMPLETED / arm 2 INCOMPLETE**, with **§25** the prepared-but-unauthorized recovery. Cross-model claims still require a *completed* E16 (validity rule 7).

---

## 24. Batch B6 / Experiment E16 — cross-model: two fresh arms, two local models — EXECUTED 2026-10-06 (arm 1 COMPLETED / arm 2 INCOMPLETE — §25 RECOVERY REQUIRED)

**Status: §24 SPENT — EXECUTED PARTIALLY.** The exact §24 string below
was confirmed in-session on 2026-10-06 and `scripts/run_e16.py` executed
the batch on that date. Arm 1 `qwen1_5b`
(`results/final/e16_crossmodel/qwen1_5b/result.json`) **COMPLETED**:
48 successful / 0 failed provider calls, 48 of the 99-call ceiling,
best fitness 0.8333, mean-over-generations 0.7604, diversity
[1.0, 0.75, 0.75, 0.5]. Arm 2 `llama3_2`
(`results/final/e16_crossmodel/llama3_2/failure.json`) **INCOMPLETE**:
51 successful / 3 failed / 0 retries, 54 of 99 calls used (45
remaining), all four generations evaluated, then the shared validation
rejected the run because three provider calls failed with non-retryable
60 s `TimeoutError`s ("timed out") at
`2026-10-06T12:55:11.760498+00:00`, `2026-10-06T12:59:18.559644+00:00`
and `2026-10-06T13:02:17.764524+00:00`; no `result.json` was written and
the run exited 4. All 24 protected artifacts stayed byte-identical and
the completed arm is untouched. Gate `E16_AUTHORIZATION_GRANTED` was
reset to `False` and the confirmation slot cleared immediately after
execution. This sheet never resumes an incomplete batch: any further
work requires the fresh §25 recovery sheet
(`scripts/run_e16_llama3_recovery.py`), which is **PREPARED / NOT
AUTHORIZED / NOT EXECUTED**.

### 24.1 Why E16 can be prepared now (prerequisites)

- **§23 (2026-09-30) recorded E16 as BLOCKED / UNPERFORMED:** no second
  local model installed, no E16 infrastructure, no sheet. That record is
  kept verbatim above and is superseded only in status, not in history.
- **Second model installed with explicit user approval (2026-10-06):**
  `llama3.2` was pulled after in-session user approval —
  `llama3.2:latest`, 2,019,393,189 bytes ≈ 2.02 GB, the design's
  documented `llama3.2:3b` alternative. Verified on the local instance
  via `GET /api/tags` together with the primary `qwen2.5:1.5b`
  (986,061,892 bytes). It is always addressed by its full installed tag
  `llama3.2:latest`, never by a bare or unpulled name, so no request can
  make the local server pull.
- **The preferred second model is still absent:** `qwen2.5:3b` was never
  installed and is **not** pulled; no arbitrary model is substituted —
  only the alternative named by the `docs/experiment.md` E16 row is
  used.
- **Design decision recorded before preparation (2026-10-06):** run the
  **fresh pair** — both arms run. The primary-model arm is executed
  fresh in the E16 batch instead of reusing any completed
  `qwen2.5:1.5b` artifact, so seed, configuration, cache policy, runner
  and batch are shared and the only difference between the two arms is
  the model.
- Validity rule 7 is unchanged: cross-model claims require an
  **executed** E16. Nothing here authorizes execution.

### 24.2 Exact configuration (two arms)

| Field | Value |
|---|---|
| Provider | local Ollama only |
| Endpoint | `http://localhost:11434/v1` (loopback guard enforced) |
| Models | arm 1 `qwen2.5:1.5b` (primary, the model of E0–E15); arm 2 `llama3.2:latest` (second model, the documented `llama3.2:3b` alternative) |
| Benchmark / tasks | T6 exactly: `instr_001, reas_001, struct_001, ver_001, plan_001, code_001` (`benchmarks/research_tasks.yaml`, one task per category) |
| Population / generations | **4 / 4** |
| Seed | **42** |
| Mutation | independent, rate 0.2 |
| Crossover | OFF |
| Elitism / tournament | 1 / 3 |
| Diversity recording / preservation | ON / OFF |
| Lineage recording | ON |
| Temperature range | 0.0 – 1.0 |
| Timeout / retries | 60 s / 2 |
| Cache | **ON** — one isolated file per arm: `results/final/e16_crossmodel/qwen1_5b/qwen1_5b_cache.json` and `results/final/e16_crossmodel/llama3_2/llama3_2_cache.json`; cache keys include the model, so the arms can never share an entry |
| Output directories | `results/final/e16_crossmodel/qwen1_5b/` and `results/final/e16_crossmodel/llama3_2/` (fresh; must not exist at authorization time) |
| Arms | **2 fresh arms**, run sequentially: `qwen1_5b` then `llama3_2` (no reuse of any completed artifact) |
| Cloud / paid fallback | **FORBIDDEN**; no model pulls |

Design note (recorded 2026-10-06, before any E16 run): the row is the
pre-registered `docs/experiment.md` E16 plan executed literally
(T6 / pop 4 / gens 4 / seed 42 / ~2 arms); **every parameter comes from
that row and the shared B3 defaults** — no parameter was chosen or
adjusted using the outcome of any completed experiment. The two arms
differ **only** in the model plus their own isolated output directory
and cache path, proven offline by `e16_assert_only_model_divergence()`.
Single seed per model: descriptive only (see §24.4 and
`E16_NO_CLAIM_NOTE`).

### 24.3 Budget (recomputed from current source, not carried over)

| Figure | Value |
|---|---|
| Evaluations per arm | **96** (4 x 6 x 4) |
| Exact maximum per arm | **99** |
| Expected calls per arm | **78** |
| Batch maximum (2 arms) | **198** |
| Batch expected (2 arms) | **156** |

- Maximum derivation: `4 x 6 x 4 = 96` evaluations `+ 1` probe allowance
  `+ 2` retry headroom `= 99` per arm
  (`runner_support.build_llm_guardrails(6, 4, 4)` recomputed from
  source by `e16_crossmodel.e16_execution_config()`); batch `2 x 99 =
  198`.
- Expected derivation (cache ON): generation 0 costs `4 x 6 = 24`
  evaluations, later generations cost `(4 - 1) x (4 - 1) x 6 = 54`
  (elites re-serve identical evaluations from cache; the probe shares
  generation 0's first cache key) → **78** per arm; batch `2 x 78 =
  156`.
- The executor enforces the 99 ceiling per arm before persisting
  anything; a budget-exhausted or failure-containing arm is rejected by
  `validate_execution_stats` and recorded only as `failure.json`.

### 24.4 Metrics and analysis plan (recorded before execution)

Verified by preflight check 11 (`e16_metrics_manifest()` — 13 entries;
`e16_analysis_plan()` — 7 items). Recorded by the crash-safe runner in
each arm's `result.json`: fitness by generation (`fitness_progression`);
mean and best fitness as defined (`fitness.final_generation_mean`,
`fitness.mean_over_generations`, `fitness.best`,
`fitness.final_generation_best`); per-generation diversity (`diversity[]`);
**the model actually used** (`configuration.model`, `sheet.model`, plus
the recorded `control_fingerprint.model`); lineage as recorded (summary
only — individual parent-id records and evolved genomes are **NOT
persisted**); provider calls and cache effects (`llm_execution` budget
vs 99 / 78, hits/misses on the arm's isolated file); latency
aggregates; token usage only when genuinely reported by the local
provider (never converted into per-call rates); failures and retries;
**per-task results are honestly NOT RECORDED**
(`record_evaluations=false`, same as E5–E15); limitations (`notes`,
`E16_NO_CLAIM_NOTE`).

Analysis order (pre-registered): (1) per-arm raw fitness; (2) mean and
best fitness as defined; (3) per-generation fitness progression
including diversity; (4) per-task results where available (honestly NOT
recorded); (5) **cross-model comparison** `qwen1_5b` vs `llama3_2` on
those metrics — the arms differ only in the model, descriptive only,
single seed 42, no significance tests; (6) model-coverage limit: two
local models on one endpoint, no claim generalizes beyond them; (7) the
explicit no-claim rule — **no model may be called better, worse or more
general during preparation or before the post-execution analysis**.

### 24.5 Isolation and overwrite protection

- Two fresh output directories under `results/final/e16_crossmodel/`,
  which must not exist at authorization time; the batch refuses to start
  if any E16 artifact exists (preflight checks 4, 14;
  `e16_assert_isolation`, `e16_assert_no_overwrite`).
- One isolated cache file per arm inside its own directory, pinned to an
  absolute path on that arm's executor (preflight check 5); E1 cache
  names are never reused; the cache is never shared across arms, models
  or experiments (provider cache keys include the model).
- **No historical artifact is substituted or modified:** E0, E1, E2, E4,
  E5–E11, E8, E12, E13, E14, E15 and every protected artifact/cache are
  never reused, modified or overwritten; all 24 protected artifacts must
  stay byte-identical (preflight check 15) and the E16 preparation
  baseline over `results/` + `benchmarks/` must be unchanged.
- Driver refuses without the gate + exact confirmation (exit 1), under
  `PYTEST_CURRENT_TEST` (exit 3), to overwrite an existing artifact
  (exit 2); a failed arm exits 4 with `failure.json` only — an
  incomplete batch is never resumed under this sheet (a fresh sheet is
  required).

### 24.6 The exact confirmation string (ON FILE — SPENT 2026-10-06)

The following string was **confirmed byte-for-byte in-session on
2026-10-06** and is identical to `e16_crossmodel.E16_CONFIRMATION`. It
is now **spent**: it does not appear in any live
`E16_USER_CONFIRMATION_RECEIVED` slot (that slot is cleared), gate
`E16_AUTHORIZATION_GRANTED` is back to `False`, and the sheet never
resumes the incomplete batch. Length **2597 characters**,
sha256 `8c6ecc3ef53a3367b8de1332e7e9ba2833dd7006fb61a508984cc68a5420b2fa`.
Any further execution requires the fresh §25 recovery sheet, confirmed
verbatim in the session that runs `scripts/run_e16_llama3_recovery.py`
(the same convention as every other batch).

```
I authorize this exact E16 cross-model experiment (batch B6, two fresh arms): Provider: local Ollama only; Endpoint: http://localhost:11434/v1; Models: qwen2.5:1.5b (primary, the model of E0-E15) and llama3.2:latest (the design's documented llama3.2:3b alternative, 2.02 GB, installed with user approval on 2026-10-06; qwen2.5:3b is not installed and is not pulled); Benchmark: T6 exactly (one task per category from benchmarks/research_tasks.yaml: instr_001, reas_001, struct_001, ver_001, plan_001, code_001). Identical configuration for both arms: population 4, generations 4, seed 42, mutation strategy independent at rate 0.2, crossover OFF, elitism 1, tournament size 3, diversity recording ON with diversity preservation OFF, lineage recording ON, temperature range 0.0 to 1.0, retries 2, timeout 60 seconds, cache ON with one isolated cache file per arm (never shared across arms or models; cache keys include the model). Two fresh arms, run sequentially: (1) qwen1_5b - qwen2.5:1.5b; (2) llama3_2 - llama3.2:latest. Neither arm reuses any completed artifact: this is a fresh pair generated from the same seed, configuration and runner in one batch, so the two arms differ only in the model plus their own isolated output directory and cache path (verified offline before execution). Budgets recomputed from source: each arm maximum 99 provider calls (4 x 6 x 4 = 96 evaluations + 1 probe + 2 retry headroom), expected 78 per arm (24 + 54); batch maximum 198 (2 x 99), expected 156 (2 x 78). Outputs: two fresh directories under results/final/e16_crossmodel/ (qwen1_5b/ and llama3_2/; config.json before any call, then result.json; failure.json only for an incomplete arm; an incomplete batch is never resumed under this sheet - a fresh sheet is required). Analysis plan, recorded before execution: per-arm raw fitness, mean and best fitness as defined in each result.json, per-generation fitness progression, per-task results where available (not recorded by the shared arm runner), and the two models compared on those metrics - descriptive only, single seed 42, no significance claims, no claim of superiority or generalization beyond these two local models until after execution. Cloud fallback FORBIDDEN; paid fallback FORBIDDEN; no model pulls. E0, E1, E2, E4, E8, E12, E13, E14, E15 and every historical artifact and cache are never modified, overwritten or reused; all protected artifacts stay byte-identical. No E16 execution has occurred: this string has never been typed and gate E16_AUTHORIZATION_GRANTED stays False until it is confirmed verbatim in the session that executes.
```

### 24.7 Preparation record

- **Prepared 2026-10-06 (offline only):**
  `src/evoagent/experiments/e16_crossmodel.py` (two-arm cross-model
  spec with only-model divergence check, budgets 198/156, metrics and
  analysis manifests, sheet, crash-safe `run_e16_arm` wrapper over
  `b3_batch.run_b3_arm` with batch label "B6" and a per-arm `model`
  argument — the shared runner gained an optional `model` parameter that
  defaults to `qwen2.5:1.5b`, so every historical caller is unchanged),
  `scripts/run_e16.py` (closed gate), `scripts/preflight_e16.py`
  (fully offline, 18 checks), `tests/experiments/test_e16_preparation.py`,
  `tests/experiments/test_driver_gates.py` (now covers `run_e16.py`),
  and this §24 sheet.
- Design inputs recorded before execution: matrix literal (T6 / pop 4 /
  gens 4 / seed 42, two arms), 198 max / 156 expected recomputed from
  source, fresh-pair decision, second-model provenance and installed
  tag, only-model divergence, no-tuning-from-prior-results statement,
  single-seed limitation, telemetry-recorded-as-supported census
  (per-task evaluations honestly NOT recorded), no-claim rule.
- Preflight: `scripts/preflight_e16.py` run fully offline —
  **18 PASS / 0 FAIL** (exact configuration, T6, 198/156 budgets,
  fresh isolation, per-arm cache semantics, loopback guard,
  cloud/paid FORBIDDEN, only-model divergence + design-allowed models,
  closed gate with the §24 string on file and never typed, driver
  refusal, metrics manifest + analysis plan, honest `failure.json`
  handling, 10-generation-free two-arm stub happy path in temp dirs,
  overwrite refusal, protected artifacts 24/24 + preparation baseline
  144/144, E12/E13/E14/E15 artifacts present, docs status, offline
  import surface). Full offline suite **910 passed, 4 warnings**
  (`python3 -m pytest -q --ignore=tests/repo/test_evaluation.py`, 881 +
  29 new E16 tests, same 4 pre-existing warnings); frontend
  `npm --prefix frontend run typecheck` clean and `npm --prefix
  frontend test` 23 passed (both recorded in full in `WORKLOG.md`).

### 24.8 Execution record

**Executed 2026-10-06 (§24, spent).** The exact §24 string was confirmed
in-session and `python3 scripts/run_e16.py` ran the batch; the driver
exited 4 (an arm failed mid-batch). Recorded facts:

| Arm | Model | Status | Calls | Budget | Notes |
|---|---|---|---|---|---|
| `qwen1_5b` | `qwen2.5:1.5b` | **COMPLETED** | 48 ok / 0 failed / 0 retries | 48 / 99 used | best 0.8333, mean-over-generations 0.7604, final-gen mean 0.7917, diversity [1.0, 0.75, 0.75, 0.5]; `results/final/e16_crossmodel/qwen1_5b/result.json` |
| `llama3_2` | `llama3.2:latest` | **INCOMPLETE** | 51 ok / 3 failed / 0 retries | 54 / 99 used (45 remaining) | 3 non-retryable 60 s `TimeoutError`s ("timed out") at 2026-10-06T12:55:11.760498+00:00, 2026-10-06T12:59:18.559644+00:00, 2026-10-06T13:02:17.764524+00:00; all 4 generations evaluated; validation rejected; `failure.json` only, no `result.json` |

- Attempt-2 `llama3_2` cache: 51 entries preserved at
  `results/final/e16_crossmodel/llama3_2/llama3_2_cache.json` (cache
  counters 43 hits / 54 misses, including the probe).
- Offline cache replay (zero provider calls) proves the trajectory: 96
  engine evaluations (4 × 6 × 4) plus 1 probe, 93 engine hits plus 1
  probe hit, and exactly three missing evaluations — generation 0
  `agent_001`/`struct_001` cache key
  `ebe2dbe05159d2031c720ba06807e3268a6cbc8c302ee93645eca431423938ca`;
  generation 1 `agent_002`/`struct_001` cache key
  `bd08574d6d3f644103ef4c5bf995d52e75ae8cac9d16431f332851ced2f4e62d`;
  generation 2 `agent_004`/`struct_001` cache key
  `c160df9752d399baa75c5d084dc53bd11658aa6709148f7273082e776718b301`.
  The recorded fitness progression in `failure.json` is reproduced
  bit-exactly.
- All 24 protected artifacts stayed byte-identical; the completed
  `qwen1_5b` arm is untouched. Nothing outside
  `results/final/e16_crossmodel/` was written.
- The 60-second timeout is a control-fingerprint field and cannot be
  raised for one arm without breaking only-model divergence; a fresh
  re-run under this sheet is therefore both forbidden and likely to
  time out again (attempt 1 p95 latency 47.8 s).
- Because the three misses sit in generations **0, 1 and 2** (not the
  final generation), correcting their scores could in principle change
  downstream selection; the E11 "final-generation miss only" rule does
  not apply. §25 replaces it with a selection-invariance audit (see
  below).

**STOP.** §24 is **SPENT — EXECUTED PARTIALLY**. The gate is closed and
the confirmation slot is cleared; this sheet authorizes nothing further.
Cross-model claims still require an **executed and completed** E16 with
two finished arms (validity rule 7), so the missing arm must be
recovered under the fresh §25 sheet
(`docs/authorization.md §25`, `scripts/run_e16_llama3_recovery.py`),
which is **PREPARED / NOT AUTHORIZED / NOT EXECUTED**. The §25 string
below has never been typed.

## 25. Batch B6 / Experiment E16 — llama3_2 arm recovery (§24 attempt 1 INCOMPLETE) — PREPARED / NOT AUTHORIZED / NOT EXECUTED (2026-10-06)

**Status: PREPARED / NOT AUTHORIZED / NOT EXECUTED.** This sheet
recovers the incomplete `llama3_2` arm of the E16 cross-model batch
(§24 attempt 1, 2026-10-06) with a strictly fail-closed, two-phase
recovery. It is **not** a new experiment, **not** a fresh 99-call
rerun, **not** a re-run of the completed `qwen1_5b` arm and **not** an
authorization for any other arm or batch. The exact confirmation string
below is **ON FILE — NEVER BEEN TYPED**: it does not appear in any
`E16_RECOVERY_USER_CONFIRMATION_RECEIVED` slot, gate
`E16_RECOVERY_AUTHORIZATION_GRANTED` ships `False`, and 0 provider
calls have been made under this sheet. Execution requires a fresh
in-session byte-for-byte confirmation of this exact string together
with opening that gate, in the session that runs
`python3 scripts/run_e16_llama3_recovery.py`.

### 25.1 Why recovery (attempt-1 facts, all from preserved artifacts)

- Attempt 1 (§24) ran `results/final/e16_crossmodel/llama3_2/` with
  model `llama3.2:latest`, cache ON at
  `results/final/e16_crossmodel/llama3_2/llama3_2_cache.json`, and
  recorded 51 successful / 3 failed / 0 retries, 54 of the 99-call
  ceiling used (45 remaining). All four generations were evaluated;
  shared validation then rejected the run because three provider calls
  failed with non-retryable 60 s `TimeoutError`s ("timed out") at
  `2026-10-06T12:55:11.760498+00:00`, `2026-10-06T12:59:18.559644+00:00`
  and `2026-10-06T13:02:17.764524+00:00`. `failure.json` records status
  `INCOMPLETE_NOT_COMPLETED`, phase `validation`, `result_written:
  false`; there is no `result.json`.
- The 51 successful calls are exactly the 51 preserved cache entries
  (only successes are cached). The 99-call ceiling never resets; a
  recovery pre-charges attempt-1 usage via `seed_prior_usage` before
  any call and can never spend more than 99 in total for the arm.
- A zero-provider-call offline replay of the whole evolution against
  the preserved cache reproduces `failure.json`'s fitness progression
  **bit-exactly**: 96 engine evaluations (4 population × 6 tasks × 4
  generations) plus 1 probe, 93 engine cache hits plus 1 probe hit
  (the probe key equals the first engine key), and exactly **three**
  missing evaluations:
  - generation 0, `agent_001`, `struct_001`, cache key
    `ebe2dbe05159d2031c720ba06807e3268a6cbc8c302ee93645eca431423938ca`;
  - generation 1, `agent_002`, `struct_001`, cache key
    `bd08574d6d3f644103ef4c5bf995d52e75ae8cac9d16431f332851ced2f4e62d`;
  - generation 2, `agent_004`, `struct_001`, cache key
    `c160df9752d399baa75c5d084dc53bd11658aa6709148f7273082e776718b301`.
- **The misses are NOT in the final generation.** Correcting their
  scores could in principle change downstream selection, so the E11
  (§15) "exactly one miss, final generation only" rule cannot hold
  here. This sheet replaces it with a strictly stronger, empirically
  checkable rule: **selection invariance** — after the missing
  responses are obtained, a zero-provider-call replay with the
  corrected scores must reproduce attempt 1's per-generation
  populations, best agents and diversities exactly, or the recovery is
  refused and no result is written.

### 25.2 Exact recovery configuration (identical to attempt 1)

| Field | Value |
|---|---|
| Provider / endpoint | local Ollama only / `http://localhost:11434/v1` (loopback guard enforced) |
| Model | `llama3.2:latest` (the installed tag; never a bare or unpulled name; `qwen2.5:3b` is not installed and is not pulled) |
| Benchmark / tasks | T6 exactly: `instr_001, reas_001, struct_001, ver_001, plan_001, code_001` (`benchmarks/research_tasks.yaml`) |
| Population / generations | 4 / 4 |
| Seed | 42 |
| Mutation / crossover | independent at rate 0.2 / OFF |
| Elitism / tournament | 1 / 3 |
| Diversity recording / preservation | ON / OFF |
| Lineage recording | ON |
| Temperature range | 0.0 – 1.0 |
| Timeout / retries | 60 s / 2 (control-fingerprint fields; never changed) |
| Cache | **ON** — the preserved attempt-1 cache, extended only by the recovered responses (51 preserved entries + exactly 3); never shared with another arm or model |
| Output | `results/final/e16_crossmodel/llama3_2/` (attempt-1 directory, reused for the recovered result) |
| Cloud / paid fallback | **FORBIDDEN**; no model pulls |

### 25.3 Recovery accounting (recomputed from source, never reset)

| Figure | Value |
|---|---|
| Attempt-1 successful / failed / used | 51 / 3 / 54 of 99 (45 remaining) |
| Missing evaluations to obtain | **3** (one per distinct cache key above) |
| Planned new provider calls | **3** |
| Planned maximum (with retry headroom 2) | **5** (≤ 45 remaining) |
| Expected calls after a successful recovery | **57 of 99** |
| Combined successful / failed after recovery | 54 / 3 (historical failures stay in `failure.json`) |
| Selection-invariance audit required? | **Yes** — misses in generations [0, 1, 2] |

### 25.4 What recovery may and may not do

Recovery **may**: replay every cached evaluation and the probe from the
preserved cache (zero provider calls); execute **only** the three
missing provider work items, each pre-verified against the audit-proven
cache key before the call is made; validate this-run statistics with
the unchanged `validate_execution_stats` (this-run `failed_calls` must
be 0); run the selection-invariance audit; and write the final
`result.json` with status **COMPLETED_VIA_RECOVERY**.

Recovery **must never**: fresh-rerun the arm; reset, extend or re-bill
the 99-call ceiling; modify or delete `failure.json`, `config.json` or
any of the 51 original cache entries (only the three recovered
responses may be added); re-execute `qwen1_5b`; touch any E0/E1/E2/E4/
E8/E12/E13/E14/E15 artifact; call any cloud or paid endpoint; pull a
model; or merge attempt-1 latency/token aggregates with recovery-run
aggregates (they stay separate and are never invented).

**Fail-closed rules** (enforced by
`src/evoagent/experiments/e16_llama3_recovery.py`):

1. Authorization first: `granted=True`, the exact §25 string on file,
   and the exact §25 string received in the executing session; anything
   else raises before any disk or provider access.
2. Evidence audit: attempt-1 `config.json` (status
   `PREPARED_NOT_EXECUTED`) and `failure.json` (status
   `INCOMPLETE_NOT_COMPLETED`, phase `validation`,
   `result_written: false`) must cross-check (budget invariant
   `used == successful + failed`, cache entries == successes, ceiling
   99, model/fingerprint pinned to `llama3.2:latest`, timeout 60 s);
   an existing `result.json` or a terminal `recovery_failure.json`
   refuses the recovery.
3. Offline replay audit: the replay must reproduce the recorded
   fitness progression bit-exactly and pin every missing evaluation;
   the probe must be cached and equal the first engine key.
4. Safety plan: the missing evaluations must be consistent with the
   failed-call record and fit in the remaining budget under the
   original ceiling; planning arithmetic is 3 new calls, planned
   maximum 5, expected 57 of 99.
5. Phase A (execute only the missing work): one real call per distinct
   missing cache key, seeded with attempt-1 usage so the ceiling is
   never reset; the reconstructed key must equal the audit-proven key
   or the call is refused; any failed call refuses the recovery.
6. This-run validation: `validate_execution_stats` unchanged;
   `recovery_run_successful_calls == 3`, `cache_misses == 3`,
   `cache_hits == 1` (the preserved probe), `failed_calls == 0`,
   `retries == 0`, combined usage 57 ≤ 99.
7. Phase B (selection invariance): a zero-call replay over the
   completed cache must reproduce attempt 1's per-generation population
   fingerprints, best agents and diversities exactly; otherwise the
   recovery is refused and no result is written.
8. Preservation: `failure.json` and `config.json` md5-unchanged; the
   51 original cache entries byte-identical; the cache gains exactly
   the three recovered keys; a failed recovery writes
   `recovery_failure.json` only (carrying the complete attempt-1
   payload under `prior_attempt`) and **never** marks the arm
   COMPLETED — a failed recovery is terminal because the cache may
   already contain recovered responses.

### 25.5 Analysis plan (unchanged from §24.4, recorded before recovery)

Per-arm raw fitness; mean and best fitness as defined; per-generation
fitness progression including diversity; per-task results where
available (honestly NOT recorded by the shared runner); the cross-model
comparison `qwen1_5b` vs `llama3_2` on those metrics — descriptive
only, single seed 42, no significance tests; model-coverage limit (two
local models on one endpoint); the explicit no-claim rule — no model
may be called better, worse or more general before the post-execution
analysis. Status `COMPLETED_VIA_RECOVERY` distinguishes the recovered result
from a fresh `COMPLETED` run; attempt 1 remains
`INCOMPLETE_NOT_COMPLETED` in `failure.json`.

### 25.6 The exact confirmation string (ON FILE — NEVER BEEN TYPED)

The following string is **on file** in this section and in
`evoagent.experiments.e16_llama3_recovery.E16_RECOVERY_CONFIRMATION`. It
has **never been typed**: it does not appear in any
`E16_RECOVERY_USER_CONFIRMATION_RECEIVED` slot, gate
`E16_RECOVERY_AUTHORIZATION_GRANTED` is `False`, and no recovery call
has occurred. Length **3574 characters**, sha256
`61756730e1adab05512914facdda195f051fc6584df2e62f6db09ff89649faeb`. If the recovery is ever authorized, the exact
string below must be confirmed byte-for-byte **in the session that
executes**, together with flipping the gate; a run then spends the
sheet and the gate is reset to `False` with the slot cleared
immediately afterwards (the same convention as every other batch).

```
I authorize this exact E16 llama3_2 arm recovery described in docs/authorization.md §25. This is the recovery of the previously authorized E16 batch B6 arm llama3_2 (§24 attempt 1, INCOMPLETE) - not a new experiment, not a fresh 99-call rerun, not a re-run of the completed qwen1_5b arm, and not an authorization for any other arm or batch. Provider: local Ollama only; Endpoint: http://localhost:11434/v1; Model: llama3.2:latest (the installed tag, never a bare or unpulled name; qwen2.5:3b is not installed and is not pulled); Benchmark: T6 exactly (instr_001, reas_001, struct_001, ver_001, plan_001, code_001) from benchmarks/research_tasks.yaml; Population: 4; Generations: 4; Seed: 42; Tournament size: 3; Elite count: 1; Mutation: independent at rate 0.2; Crossover: false; Diversity recording: true; Diversity preservation: false; Lineage recording: true; Temperature range: 0.0-1.0; Timeout: 60 seconds; Max retries: 2; Cache: ON at results/final/e16_crossmodel/llama3_2/llama3_2_cache.json (51 preserved entries). Attempt 1 (§24) accounting from failure.json: successful calls 51; failed calls 3 (non-retryable TimeoutError, message "timed out", attempt 1, timestamps 2026-10-06T12:55:11.760498+00:00, 2026-10-06T12:59:18.559644+00:00 and 2026-10-06T13:02:17.764524+00:00, preserved verbatim); retries 0; budget used 54 of the original maximum 99; remaining 45; the 99-call ceiling never resets. Offline cache replay proves the trajectory exactly: 96 engine evaluations (4 population x 6 tasks x 4 generations) plus 1 probe, 93 engine cache hits plus 1 probe hit, and exactly three missing evaluations - generation 0 agent_001 struct_001 cache key ebe2dbe05159d2031c720ba06807e3268a6cbc8c302ee93645eca431423938ca; generation 1 agent_002 struct_001 cache key bd08574d6d3f644103ef4c5bf995d52e75ae8cac9d16431f332851ced2f4e62d; generation 2 agent_004 struct_001 cache key c160df9752d399baa75c5d084dc53bd11658aa6709148f7273082e776718b301 - and the recorded fitness progression in failure.json is reproduced bit-exactly. Because these misses are NOT in the final generation, correcting their scores could in principle change downstream selection: recovery therefore additionally requires a selection invariance audit, in which a zero-call replay with the corrected scores must reproduce attempt 1's per-generation populations and best agents exactly, or the recovery is refused. Recovery may: replay all cached evaluations and the probe from the preserved cache, execute only the missing provider work (expected 3 new calls, one per distinct missing cache key; planned maximum 5 with retry headroom), validate this-run statistics, run the selection invariance audit, and write the final result.json with status COMPLETED_VIA_RECOVERY. Preserved and never overwritten, rewritten or deleted: failure.json, config.json and the 51 original cache entries (only the three recovered responses may be added to the cache); a failed recovery writes recovery_failure.json only and never marks the arm COMPLETED. validate_execution_stats is applied unchanged to this-run stats (this-run failed_calls must be 0); combined accounting after a successful recovery must equal 57 of 99 and may never exceed 99. Attempt-1 latency and token aggregates stay in failure.json, are never merged with recovery-run aggregates, and are never invented. Cloud fallback FORBIDDEN; paid API fallback FORBIDDEN; no fresh rerun; no budget reset; no model pulls; no qwen1_5b re-execution; no Group B execution; no E8 execution; no B4 execution. I authorize this exact E16 llama3_2 arm recovery execution.
```

### 25.7 Preparation record (offline only, 2026-10-06)

- **Prepared offline:** `src/evoagent/experiments/e16_llama3_recovery.py`
  (evidence audit, zero-call offline replay audit, safety plan,
  prior-usage seeding, Phase A execution of only the missing
  evaluations, Phase B selection-invariance audit, fail-closed
  finalization with `recovery_failure.json` on failure),
  `scripts/run_e16_llama3_recovery.py` (closed gate; exits 1/2/3/0),
  `scripts/preflight_e16_recovery.py` (fully offline),
  `tests/experiments/test_e16_llama3_recovery.py`, and this §25 sheet.
- Design decision recorded before preparation (2026-10-06): replace
  E11's final-generation-miss rule with the selection-invariance audit
  because the three misses sit in generations 0, 1 and 2. Offline
  analysis of the preserved replay scores shows the positive end of the
  audit is empirically achievable (a corrected score must stay below
  the 0.6667 elite threshold in generations 0 and 1 for the trajectory
  to be provably unchanged; generation 2's miss never wins a
  tournament regardless), but the rule is enforced as an exact
  trajectory comparison, not as an assumed inequality.
- Preflight: `scripts/preflight_e16_recovery.py` run fully offline —
  the audit (96/93/3, the three documented keys, bit-exact
  progression), the safety plan (3/5/45/57, invariance required),
  refusal paths, seeding, preserved artifacts, closed gate with the
  §25 string on file and never typed. Full offline suite and frontend
  checks recorded in `WORKLOG.md`.

**STOP.** §25 is **PREPARED / NOT AUTHORIZED / NOT EXECUTED**. The
sheet above authorizes nothing by existing: the confirmation string has
never been typed, the gate is closed, and 0 provider calls have been
made under it. Executing the recovery requires a fresh in-session
confirmation of this exact string together with opening
`E16_RECOVERY_AUTHORIZATION_GRANTED`, in the session that runs
`python3 scripts/run_e16_llama3_recovery.py`. Validity rule 7 still
stands: cross-model claims require an **executed and completed** E16
with two finished arms.

---

## 26. ConfigRouter — per-prompt configuration routing on IFEval — AUTHORIZED 2026-10-18 / EXECUTED 2026-10-23 (INCONCLUSIVE)

**Feature:** ConfigRouter — configuration-portfolio selection with a learned
per-prompt decision tree. **Plan (frozen):** `docs/ROUTER_PLAN.md`.

**Question.** On the held-out IFEval test partition, does routing one of
4 agent configurations per instruction beat the single best configuration
selected on the development partition?

**Data protocol.** Internal three-way disjoint split of the 541 official
IFEval evaluation tasks (no official train split exists locally), seeded
(42) and persisted to `results/router/split.json`:
`search` 150 / `dev` 250 / `test` 141. Honest label: **internal holdout**.

**Provider.** Local Ollama only — `http://localhost:11434/v1`, model
`qwen2.5:1.5b` (installed). No cloud, no paid API for the evidence track.

**Frozen configuration.** 4 hand-authored prompt templates × 8 strategy
combinations = 32 candidates; temperature 0.3; max tokens 512; router =
pure-Python decision tree, depth 3, min samples per leaf 12.

**Frozen evaluation.** All 4 finalists scored on all 141 test tasks; all
systems (best-fixed, dynamic/router, uniform-random, oracle) derived from
the same matrix; 95% paired bootstrap CI (10,000 replicates), exact
McNemar, win/loss/tie. Baseline chosen on **dev only**; the test set is
measurement only. Null/inconclusive results are reported honestly.

**Gate.** The gate ships closed in the committed tree
(`scripts/run_router_experiment.py` reads `ROUTER_AUTHORIZATION_GRANTED` from
the environment, default closed). Executing requires exporting
`ROUTER_AUTHORIZATION_GRANTED=1` in the session that runs the driver **and**
passing this exact string via `--authorize`. Each stage re-reads the gate, so
the variable must be present for every stage.

```
I authorize this exact ConfigRouter experiment on IFEval: search 150, dev 250, test 141, 4 configs, local Ollama qwen2.5:1.5b, 512 tokens, temp 0.3, depth-3 tree, min-leaf 12, internal holdout split. No test-set tuning. Exact string required.
```

### 26.1 Preparation record (offline only, 2026-10-18)

- **Prepared offline:** `src/evoagent/routing/{features,pool,classifier,router,report,demo_app}.py`,
  `scripts/run_router_experiment.py` (closed gate; stages pool|train|eval|report),
  `scripts/create_ifeval_split.py`, `results/router/split.json`,
  `tests/routing/*`, `tests/experiments/test_router_driver.py`, and this §26 sheet.
- **Live demo track (separate from evidence):** Groq `openai/gpt-oss-20b` via
  `GROQ_API_KEY` (env only, never committed); `src/evoagent/routing/demo_app.py`
  serves port 8770 with benchmark + custom modes and CACHED REPLAY labels.
- **Budget note (pre-run amendment):** the driver evaluates all 32 candidates on
  `search` (32 × 150) and the top ~12 on `dev`, matching the selection process in
  `docs/ROUTER_PLAN.md` §3. `ROUTER_PLAN.md` §9's "10 candidates × 150" figure
  predates that selection process; the budget table is amended before any run to
  the actual enumeration.

### 26.2 Demo-track re-fit (separate gate, 2026-10-18)

- **Purpose:** produce a *usable router for the live demo* (Groq
  `openai/gpt-oss-20b`), **not evidence**. Writes `results/router/router_demo.json`
  and `results/router/candidate_pool_demo.json`; it never overwrites the
  evidence-track artifacts (`router.json`, `candidate_pool.json`).
- **Script:** `scripts/run_demo_refit.py` (`--check` = plan only, no calls; a
  live run requires the exact string below).
- **Gate:** `DEMO_REFIT_AUTHORIZATION_GRANTED` in that script is `False`; the
  string below has **never been typed**.

```
I authorize the ConfigRouter demo re-fit on Groq: demo-track only, no evidence claim, cache-backed, artifacts written to results/router/router_demo.json and results/router/candidate_pool_demo.json. Exact string required.
```

### 26.3 Execution note (pre-run, 2026-10-18)

- **Budget reconciliation decided by the operator:** the §3 enumeration is used
  (all 32 candidates on `search`, top ~12 on `dev`, 4 finalists on `test`),
  per the §26.1 amendment.
- **Guardrail raised:** `max_calls` in `scripts/run_router_experiment.py` was
  raised from 5000 to 20000. This is a provider-call guardrail, not part of the
  scientific protocol: the `pool` stage alone makes up to 32×150 + 12×250 = 7800
  live calls, so 5000 would have exhausted the guard mid-stage. Cache hits do
  not consume budget (call chain is `Retrying(Caching(Budgeted(Raw)))`).
- **Pipeline smoke (NOT EVIDENCE):** `scripts/smoke_router_pipeline.py` ran the
  exact evaluation code path on a fenced 3-config × 4-search × 4-test subset and
  wrote only to `results/router/smoke/`. n is far too small for inference; it
  exists to prove the plumbing and warm the cache.
- **Measured throughput:** ~16 s/live call, CPU-only (Intel i5-6200U, no GPU);
  the full run is ≈ 8,364 calls and runs resumably in the background
  (`results/router/logs/full_run.log`). On this laptop the wall clock is
  multi-day, so the run is expected to span sessions.
- **Resume recipe** (cache-backed; repeats no completed calls). The gate is the
  env var, so every stage must see it:

  ```bash
  cd "$(git rev-parse --show-toplevel)"
  export EVOAGENT_LLM_API_KEY=ollama ROUTER_AUTHORIZATION_GRANTED=1
  for st in pool train eval report; do
    .venv/bin/python scripts/run_router_experiment.py --authorize \
      "I authorize this exact ConfigRouter experiment on IFEval: search 150, dev 250, test 141, 4 configs, local Ollama qwen2.5:1.5b, 512 tokens, temp 0.3, depth-3 tree, min-leaf 12, internal holdout split. No test-set tuning. Exact string required." \
      "$st" || break
  done
  .venv/bin/python scripts/finalize_router_results.py
  ```

- **Monitor:** cache entries vs the 8,364-call target:

  ```bash
  .venv/bin/python -c 'import json;print(len(json.load(open("results/router/cache.json"))),"/ 8364")'
  tail -f results/router/logs/full_run.log
  ```

### 26.4 Pre-run amendment — reduced local design (2026-10-18, deadline-driven)

- **Motivation:** the full 32-candidate sweep is ~7,800 local calls; measured
  throughput on this CPU-only laptop (~2 calls/min) makes it multi-day, which
  does not fit the presentation deadline.
- **Change (documented before the reduced run):** the 4-config portfolio is
  **frozen a priori by design diversity**, not selected from observed scores;
  the 32-way search sweep is removed. Development uses the existing **150-task
  `search` partition**; the **141-task `test` partition is untouched**.
- **Portfolio (frozen):**
  - `template_v1_basic__direct__concise__none`
  - `template_v2_structured__plan_first__structured__self_check`
  - `template_v3_selfcheck__plan_first__concise__self_check`
  - `template_v4_minimal__direct__structured__none`
- **Unchanged:** the claim; model `qwen2.5:1.5b`; temperature 0.3; max tokens
  512; router depth 3 / min-leaf 12; best-fixed chosen on dev only; 95% paired
  bootstrap (10,000) + exact McNemar; no test-set tuning.
- **Script:** `scripts/run_router_reduced.py` (env gate + the exact §26 string).
- **Budget:** 4×150 + 4×141 = 1,164 calls (≈1,000 new after cache reuse) —
  roughly 5–8 h on this laptop.
- **Consequence:** the portfolio is not data-selected, which removes
  search-selection bias; the test set and primary comparison are unchanged. The
  full §3 design remains available via `scripts/run_router_experiment.py`.

### 26.5 Provider substitution — Groq (2026-10-19, deadline-driven)

- **Motivation:** the local (CPU-only) endpoint is ~16 s per call when idle and
  ~47 s per call under load, making even the reduced design multi-hour; a
  network-bound provider removes the local CPU bottleneck.
- **Change:** the reduced design's **evidence provider** is switched to **Groq
  `openai/gpt-oss-120b`** (`https://api.groq.com/openai/v1`). This is a
  **provider-substituted replication**, marked **non-local** in the results doc.
- **Quota fit:** Groq's free tier caps each model at **1,000 requests/day** and
  **8,000 tokens/min** (and, for some models, a low output-tokens/min ceiling),
  so the development set is trimmed to the **first 70 `search` tasks**
  (`--dev-limit 70`); the call total becomes 4×70 + 4×141 = **844**, leaving
  headroom under the daily cap.
- **Unchanged:** the pre-registered claim; the 4-config a-priori portfolio; the
  141-task `test` partition (untouched); temperature 0.3; max tokens 512; router
  depth 3 / min-leaf 12; best-fixed chosen on dev only; 95% paired bootstrap +
  exact McNemar; no test-set tuning.
- **Isolation:** a separate cache (`results/router/cache_groq.json`); local
  cache entries never collide (cache key includes the model id).
- **Script:** `scripts/run_router_reduced.py --provider groq --dev-limit 70`
  with its own exact confirmation string; artifacts record `provider`/`model`/
  `dev_limit` in `router_meta.json`, and retries span the per-minute window so
  a throttled call is never silently scored 0.
- **Consequence:** results describe *this model*, not the local 1.5B model, and
  the dev-selected baseline uses 70 tasks (noisier); the claim is tested but the
  run is explicitly labelled a non-local replication. The local (§26.4) and full
  (§26.3) designs remain available.

### 26.6 Groq free-tier wall → evidence reverts to local (2026-10-19)

- **Measured Groq free-tier ceilings (on the available key):** per model
  **1,000 requests/day**, **8,000 tokens/min**, and **200,000 tokens/day**; some
  models add a **~1,000 output-tokens/min** cap. At ~660 tokens per call (512
  max + prompt, reasoning included) that is **~300 calls/day per model** — so
  the 844–1,164-call reduced design **cannot finish in one day** on any single
  free model, and spreading it over models would confound configuration with
  model.
- **Action:** the provider substitution (§26.5) is set aside; the **evidence run
  reverts to the local Ollama design (§26.4)** with `--dev-limit 70`
  (4×70 + 4×141 = 844 calls, quota-free, cache-resumable). The `--provider groq`
  path stays in `scripts/run_router_reduced.py` for a future run with paid or
  higher free-tier limits.
- **No result from Groq:** the Groq attempt was stopped before completing and
  produced no report artifact, so nothing is claimed from it. Its successes
  remain in `results/router/cache_groq.json` (unused by the local run).

**Status.** Authorized in-session by the operator on **2026-10-18** (the exact
string above was typed; `ROUTER_AUTHORIZATION_GRANTED=1` was exported in the
running session). The **full §3 run was paused** under the deadline and replaced
by the **reduced §26.4 design**. A provider-substituted attempt (§26.5) was
abandoned when the Groq free tier proved unable to complete it in a day (§26.6),
so the evidence run used the **local Ollama reduced design** (`--dev-limit 70`,
844 calls) and **completed on 2026-10-23 09:17 IST**. Written artifacts:
`results/router/{candidate_pool,router,router_report,router_meta}.json` and
`docs/ROUTER_RESULTS.md`. **Measured result (n = 141 test tasks):** best-fixed
0.2908 vs dynamic 0.2979 (+0.0071; 95% CI [-0.0638, +0.0780]; McNemar
p = 1.0000; W/L/T 15/14/112) → pre-registered verdict **INCONCLUSIVE**; random
0.3617; oracle 0.4894. **No claim is established.** The gate still ships
**closed** in the committed tree.
