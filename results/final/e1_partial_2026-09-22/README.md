# PARTIALLY EXECUTED — INCIDENT EVIDENCE — NOT A COMPLETED RESEARCH RESULT

These files are preserved evidence from the interrupted authorized E1 attempt
of 2026-09-22. They MUST NOT be treated as a completed E1 experiment, must
NOT be reused as cache for any future E1 run, and must NOT be merged with a
new budget.

## Classification

PARTIALLY EXECUTED / ABANDONED AS PRIMARY RESEARCH EVIDENCE

## Verified facts (recovery audit, 2026-09-23)

- Seed 42 evolution completed in memory (engine.run returned; rotation to seed 43 proven by file birth 18:42:23).
- Seed 43 evolution completed in memory (rotation to seed 44 proven by file birth 19:02:37).
- Seed 44 stopped during execution (last write 19:05:23; gen0 incomplete; engine.run never returned).
- Baseline never ran (`e1_cache_baseline.json` never created).
- `result.json` never existed for this attempt.
- 295 successful provider responses preserved: seed42=144, seed43=126, seed44=25.
- Failure count: UNKNOWN (unrecoverable — execution log lost with /tmp).
- Retry count: UNKNOWN (unrecoverable).
- Exact previous `budget_used_calls`: UNKNOWN (unrecoverable).
- The prior process was manually stopped.
- Fitness/generation metrics for seeds 42/43 were in-memory only and were lost; caches hold raw responses only.

## Original locations (also left in place, unmodified)

- `results/final/e1_research/e1_cache_seed_42.json` — md5 `57d5875177281382d667e88e8860760e`
- `results/final/e1_research/e1_cache_seed_43.json` — md5 `71c73dbdfa31d8a680929cf8b5bda8ed`
- `results/final/e1_research/e1_cache_seed_44.json` — md5 `157e7186badd3c65879f554fe00e8a20`

Copies in this directory were verified byte-identical (same md5) at archive time.

## Archive copies

- `e1_cache_seed_42.json` (32271 bytes, mtime 2026-09-22 18:42:21 +0530)
- `e1_cache_seed_43.json` (39224 bytes, mtime 2026-09-22 19:02:37 +0530)
- `e1_cache_seed_44.json` (6524 bytes, mtime 2026-09-22 19:05:23 +0530)

## Fresh E1

A completely fresh E1 run uses `results/final/e1_research_fresh/` with its own
empty cache files. No file from this archive may be copied there. The previous
attempt is not resumed and does not count toward the new 669-call budget.

## Rules

1. Never delete valid partial evidence.
2. Never treat this as a completed E1 study.
3. Never merge these responses with a new run automatically.
4. Never silently restart from a partially completed seed using these files.
5. Never reuse cache across seeds or with the fresh run.
6. Never fabricate missing generations/calls/metrics/failure statistics.
7. RQ-1 remains INCOMPLETE.
