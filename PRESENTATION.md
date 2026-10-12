# Presentation Pack — EvoAgent (Review, 2026-10-12)

Slide-by-slide outline with the exact numbers to say, a 3-minute live demo script,
and anticipated questions with truthful answers. Every figure here is read from an
artifact in this repository — verify with the commands inline before presenting.

**The honest story in one line:** *We built a fully tested, auditable
evaluate-and-evolve harness for local LLM agents, ran a pre-registered case study, and
when the data showed evolution could not beat the naive baseline we diagnosed exactly
why instead of hiding it.*

---

## Slide 1 — Problem

- LLM agents are configured by hand: system prompt, planning/reasoning/verification
  strategy, temperature. Tuning = manual trial and error.
- **Question:** can evolutionary optimization find better agent configurations
  automatically, with measurable evidence, on free local models (no cloud APIs)?

## Slide 2 — What we built (architecture)

```text
Benchmark tasks (YAML) → Executor (Mock | LLM+guardrails) → Evaluator (verifiable
scorers) → Fitness → Evolution engine (select/mutate/crossover/elitism) → Dashboard
```

- **Genome:** model · system prompt · planning · reasoning · verification · temperature.
- **Guardrails:** per-run call budget, response cache, retries with backoff, timeout
  override, per-session authorization gates (all gates ship **closed**).
- **Two modes:** deterministic mock (offline, seed 42) and real local LLM (Ollama).

## Slide 3 — Engineering deliverables (the primary artifact)

| Item | Evidence |
|---|---|
| **1081 tests passing**, 4 pre-existing warnings | `pytest -q --ignore=tests/repo/test_evaluation.py` |
| Official IFEval checkers vendored + fidelity-tested (832/834 byte-identical to upstream) | `src/evoagent/evaluation/ifeval/`, `tests/evaluation/test_ifeval_scorer.py` |
| GSM8K numeric exact-match scorer | `tests/evaluation/test_numeric_em.py` |
| Bounded parallel evaluation (ThreadPool, serial-identical at 1) | `tests/evolution/test_parallel_evaluation.py` |
| Stdlib-only statistics (bootstrap CI, Wilson CI, paired bootstrap) | `src/evoagent/experiments/stats.py`, 43 tests |
| Early-stop, seed-keyed minibatch fitness, crash-safe checkpointing | `tests/evolution/test_early_stop_minibatch.py` |
| Read-only dashboard (GET-only API, React UI, drift-guarded docs) | `npm --prefix frontend run build && python -m evoagent.dashboard.api_server` |
| 24 protected artifacts md5-identical across all passes | `results/final/final_research/INTEGRITY_AUDIT.md` |

## Slide 4 — Research history (E0–E16, what the earlier phase established)

- 18 experiment groups, **1,822 provider calls**, all on local Ollama `qwen2.5:1.5b`.
- **Headline:** evolution did **not** beat manual design — E1 evolved mean 0.507 vs
  manual baseline 0.611; budget-matched random search best 0.611.
- Ablations (mutation rate, guided mutation, crossover, elitism, pop size, gene
  ablation, 10-generation run): no arm produced a reproducible improvement.
- Robustness R = 0.936 over k=3 re-evaluations; diversity trigger never fired (RQ-S4
  honestly marked unanswered).

## Slide 5 — New phase: standard verifiable benchmarks

- **IFEval** (400 train / 141 held-out): instruction-following, checked by the official
  constraint checkers — no LLM judge, no vibes.
- **GSM8K** (150): grade-school math, numeric exact match.
- Ingested reproducibly (`scripts/ingest_*.py`); held-out test split kept untouched.

## Slide 6 — Pilot result (complete, 150 calls)

| Benchmark | Naive prompt | Chain-of-thought prompt |
|---|---|---|
| IFEval mean / strict (n=50) | **0.45 / 0.36** | 0.24 / 0.14 |
| GSM8K mean (n=25) | **0.12** | 0.04 |

**Takeaway:** on sub-3B models, more prompt "strategy" actively hurts. Naive wins
decisively. (0 execution failures, 4.4 calls/min.)

## Slide 7 — Case study (pre-registered, ran to partial completion)

Protocol frozen before first call: pop 6, 8 generations, elite 1, tournament 3,
mutation 0.2, fitness = instruction score on seed-keyed minibatch of 12, budget-matched
random control, 3 seeds, held-out test for the final claim.

**Seed 42 evolve arm (complete, 8 generations):**

```text
best/fitness: 0.542 → 0.486 → 0.389 → 0.417 → 0.292 → 0.472 → 0.458 → 0.528
population mean: 0.375 → 0.486
```

- Generation-0 best **was** the naive seed (0.542). Final best: 0.528. **Evolution never
  surpassed its starting naive agent** on the training minibatch — though population
  mean improved 0.375 → 0.486.
- Runs were stopped at 1,330 total new calls; controls partial, held-out never run.

## Slide 8 — Root-cause analysis (why evolution could not win)

Diagnosed from source + artifacts, zero provider calls:

1. **Search-space conformance defect** — the pre-registered space includes
   `system_prompt`, but the mutator only flips 3 strategy enums + temperature
   (~54 configs). The pilot proved prompts matter most, and prompts were frozen after
   generation 0. *(Fix designed, default-off, not shipped — disclosed.)*
2. **128-token cap** truncates length-constrained tasks (40 train constraints need
   ≥100 words ≈ >128 tokens) — unsatisfiable ceiling for every arm.
3. **Minibatch n=12 noise** explains the ±0.1 generation swings (pre-registered; the
   final held-out eval was supposed to arbitrate and was never reached).

**No claim was tested to a conclusion; nothing was fabricated to create one.**
Full write-up: `docs/CASE_STUDY_RESULTS.md`.

## Slide 9 — Honest status table

| Pre-registered claim | Status |
|---|---|
| Evolved > naive on held-out IFEval, 3 seeds, CI | **NOT TESTED** (1/3 arms done, held-out untouched) |
| Evolved vs random control | **NOT TESTED** (controls partial) |
| Transfer to llama3.2:3b | **NOT RUN** |

E16 cross-model likewise remains partially executed with its recovery unexecuted.

## Slide 10 — Conclusions

1. A complete, tested, auditable offline harness exists (1081 tests, verifiable
   scorers, guardrails, dashboard) — the engineering artifact is done.
2. On sub-3B models, naive prompting beats strategy prompting (pilot, clean result).
3. Evolution under a restricted search space did not beat naive (seed 42), and we can
   explain precisely why — defect, cap, noise — with evidence for each.
4. The framework to finish the claim (data, scorers, stats, drivers, tests) is in the
   repo; completing it is a bounded compute run, not new engineering.

---

## Live demo script (3 minutes, network-free)

Run from repo root, in this order:

```bash
# 1. Test suite — say: "1081 tests, all green, deterministic, zero LLM calls"
pytest -q --ignore=tests/repo/test_evaluation.py

# 2. Deterministic evolution run — say: "seed 42, mock executor, full pipeline"
python -m evoagent                            # = demo subcommand
python -m evoagent eval --preset cot --temperature 0.4   # say: "offline genome scoring (mock landscape, scores 1.0)"
python -m evoagent analyze                    # say: "read-only stats from the saved artifact"

# 3. Dashboard — say: "read-only view of real artifacts, GET-only API"
npm --prefix frontend run build        # (pre-built if short on time)
python -m evoagent.dashboard.api_server   # open http://127.0.0.1:8765/
```

Then show one artifact if asked for proof:

```bash
python -c "import json; r=json.load(open('results/case_study/seed_42/evolved/result.json')); print([round(g['best_fitness'],3) for g in r['generations']])"
```

Do **not** run any `scripts/run_*.py` driver live (they are authorization-gated by
design and make provider calls).

---

## Anticipated questions — truthful answers

**Q: Did evolution improve the agent?**
A: Not on the evidence we have. In the complete seed-42 run the best fitness never
exceeded the naive seed (0.542 → 0.528). The pre-registered claim was never tested to a
conclusion because the held-out evaluation was not run after we stopped for time. We
report that as NOT TESTED, not as a pass or a fail.

**Q: Why run it at all if the search space was defective?**
A: The defect was found by root-cause analysis *after* the run, in source inspection.
We chose to publish the runs as executed plus the diagnosis rather than patch silently
and present different numbers. The fix is designed but unshipped, clearly documented.

**Q: Isn't 128 tokens too low?**
A: It is a pre-registered cap matching the earlier phase; we identified it truncates
~40 length-constrained tasks. It affects all arms equally. It is listed as a root cause
of the flat ceiling, not a one-sided handicap.

**Q: Your pilot says naive beats CoT — isn't that just a bad CoT prompt?**
A: It is one CoT prompt, tested n=50 on IFEval and n=25 on GSM8K with 0 failures. We
claim only what we measured: *this* prompt, *this* model, these benchmarks. It is also
consistent with our E0–E15-era findings that strategy prompts don't help small models.

**Q: Where is the statistical significance testing?**
A: The statistics module (paired bootstrap, Wilson CI) is implemented and tested —
`src/evoagent/experiments/stats.py`, 43 tests — but applying it requires the completed
3-seed held-out evaluation, which was not run. Reporting CIs on partial training
minibatches would be misuse, so we didn't.

**Q: What actually cost time / where were the hard parts?**
A: (1) fidelity-testing the vendored official IFEval checkers (834 constraints,
byte-identical provenance); (2) making evaluation thread-safe without changing serial
behavior (byte-identical results at max_workers=1); (3) crash-safe checkpoint/resume
under real Ollama failures; (4) the root-cause analysis itself.

**Q: What would you do with one more week?**
A: Ship the default-off `prompt_pool` fix, re-run the six arms (~2,600 calls), evaluate
the untouched IFEval-141 held-out split, and report paired bootstrap CIs — the
entire pipeline for this already exists and is tested.

**Q: Is any of this fabricated?**
A: No. Every number shown is printed from a JSON artifact in the repo; commands are in
this pack. Historical artifacts are md5-pinned and unchanged; the suite re-verifies
them. Where evidence doesn't exist we wrote NOT TESTED rather than a number.

---

## Before you present — 10-minute verification checklist

```bash
pytest -q --ignore=tests/repo/test_evaluation.py   # expect: 1081 passed, 4 warnings
python -c "import json; print(json.load(open('results/pilot/pilot_report.json'))['ifeval']['naive']['mean_score'])"  # 0.45
git status --short | head                          # note: uncommitted work is the Day 0-1 phase
```

If the test count ever differs, say the measured number, not this document's.
