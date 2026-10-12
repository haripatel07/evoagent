# Correction Notice — dated 2026-09-30 / 2026-10-06 snapshots in this folder

**Added:** 2026-10-09 (offline; zero provider calls, zero model pulls)
**Scope:** `EXPERIMENT_STATUS_MATRIX.csv`, `EVIDENCE_INVENTORY.json`,
`KEY_MEASURED_RESULTS.json` and the two markdown snapshots that carry their
own inline notices.

Nothing in this folder has been rewritten or deleted. These snapshots are
dated evidence: they are correct *as of their generation time* and are kept
that way. What has changed since is recorded here and in the inline notices
at the top of `RQ_EVIDENCE_SYNTHESIS.md` and `LIMITATIONS_AND_UNAVAILABLE.md`.

## What changed after 2026-09-30

| Snapshot claim | Current reconciled fact |
|---|---|
| E16 status: `BLOCKED / UNPERFORMED`, "second model not installed" | **E16 PARTIALLY EXECUTED** — 2026-10-06, `docs/authorization.md` §24 authorized in-session and **SPENT** |
| E16 calls: `0`, "E16 excluded from totals" | arm `qwen1_5b` **48** calls (COMPLETED), arm `llama3_2` **54** calls (INCOMPLETE) = **102** |
| Total provider calls: `1,720` | `1,720` (E0–E15) **+ 102** (E16) = **1,822** |
| Completed artifacts: `27` | **28** completed `result.json` (27 + E16 arm 1) **+ 1** honest `failure.json` (E16 arm 2) = **29** records |
| "Cross-model conclusions unavailable because no second model exists" | Still unavailable, but the reason is now: arm 2 incomplete **and** the §25 recovery sheet is PREPARED / NOT AUTHORIZED / NOT EXECUTED (0 calls). Validity rule 7 unchanged. |
| `test_protected_artifacts_intact — 2 passed` | `test_protected_artifacts_are_unchanged — 1 passed` (the old node id does not exist) |
| Test count `910 passed` | Dated. Run `pytest -q --ignore=tests/repo/test_evaluation.py` for the live count. |

## E16 execution facts (MEASURED, 2026-10-06)

- Session: `authorization.granted = true`, `session_date = 2026-10-06T12:51:00.688052+00:00`
- Arm 1 `qwen1_5b` (`qwen2.5:1.5b`): **COMPLETED**, 48/99 calls, best fitness
  0.8333, mean over generations 0.7604, `results/final/e16_crossmodel/qwen1_5b/result.json`
- Arm 2 `llama3_2` (`llama3.2:latest`): **INCOMPLETE**, 54/99 calls (51 ok, 3
  non-retryable `TimeoutError`), 4/4 generations, **no `result.json`**,
  `results/final/e16_crossmodel/llama3_2/failure.json`, driver exit code 4
- Arms ran **sequentially**, 0 shared cache keys, each arm's own isolated cache
- Gate `E16_AUTHORIZATION_GRANTED` is `False` again and ships `False`
- §25 recovery: prepared, never typed, 0 provider calls

Full arithmetic, the stale-by-design `status` fields and the 12-row status
claims reconciliation:
[`01_e16_provenance_reconciliation.md`](../remediation/01_e16_provenance_reconciliation.md).

## Reading rule

Read a dated snapshot *with* this notice. Where the two disagree, the
artifacts under `results/final/e16_crossmodel/` and
`docs/authorization.md` §24–§25 win; the snapshot keeps its original text as
a record of what was known when it was written.
