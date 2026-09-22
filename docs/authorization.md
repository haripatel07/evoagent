# EvoAgent — Real-LLM Execution Authorization Workflow

> **Authority:** This document is the repository's only legitimate specification for authorizing real-LLM (live provider) execution. It exists because Phase 12 Stage 4A verified that the repository previously had **no** in-repo security-classifier, **no** authorization gate field, and **no** documented workflow, while the earlier halted pilot recorded the preserved reason `security_classifier_denied_execution_authorization_not_established`.
>
> Status: **ACTIVE (design).** No real-LLM call has been executed under it. Authorization has **not** been granted for any execution yet.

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

Before requesting authorization, the actor (OpenCode / a CLI) must print the full sheet for the proposed run:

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

Any deviation from this sheet invalidates the authorization and requires a fresh confirmation.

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

## 8. Phase 12 OpenCode Pilot (the smallest next permitted run)

The only run currently eligible for authorization is the Phase 12 OpenCode pilot:

- **Task:** `coding_001` → `14` (arithmetic) — exactly one task.
- **Population:** 2; **Generations:** 1; **Seed:** 42; **max calls:** 5; **timeout:** 30 s; **retries:** 1; **cache:** disabled.
- **Provider:** local Ollama only; model `qwen2.5:1.5b`; endpoint `http://localhost:11434`.
- **Output:** `results/phase12_opencode_pilot/` — written only when this workflow's authorization gate is cleared (or as an honest `STOPPED_BEFORE_CALLS` record if it is not).
- **Fallback:** none. Cloud / paid APIs are forbidden.

Until a run clears Sections 2–3 in a fresh session, the pilot's status remains **BLOCKED pending explicit user authorization**.