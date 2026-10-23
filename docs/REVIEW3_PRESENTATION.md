# Review 3 Presentation Pack — EvoAgent / ConfigRouter

Slide-by-slide outline with the exact numbers to say, a live demo script, and
anticipated questions with truthful answers. This pack covers **only the Review 3
deliverable (ConfigRouter)**. Every figure is read from an artifact in this
repository — verify with the commands inline before presenting.

**The honest story in one line:** *Instead of hand-tuning one agent configuration,
we let the agent choose a configuration per instruction — and we froze the claim,
the split, and the decision rule before running anything, so the result cannot be
massaged after the fact.*

> **Current status: EXECUTED (2026-10-23) — verdict INCONCLUSIVE.** The reduced
> design (§26.4) ran on local Ollama: 4 a-priori configurations, dev = first 70
> `search` tasks, test = all 141. Best-fixed **0.2908**, dynamic **0.2979**
> (difference **+0.0071**, 95% CI **[-0.0638, +0.0780]**, McNemar p = 1.0000,
> W/L/T 15/14/112). Random **0.3617**, oracle **0.4894**. Say this plainly: the
> point estimate favours routing but the effect is **not established**. The demo
> is a plumbing demonstration, not evidence.

---

## Slide 1 — Problem

- An LLM "instruction-following agent" is configured by hand: prompt template,
  planning / reasoning / verification strategy, temperature, output length.
- One configuration is a poor compromise: a config that is best on multi-step
  arithmetic instructions is often not best on "answer in exactly N words".
- **Question:** can we **route each instruction to the configuration most likely
  to satisfy its constraints**, and does that beat the single best configuration?

## Slide 2 — What we built (the idea)

```text
Instruction → feature extractor → decision tree (depth 3) → chosen configuration
                                                                     ↓
                                                          IFEval constraint checkers
                                                                     ↓
                                                                  satisfied?
```

- **Portfolio (executed, §26.4):** **4 configurations frozen a priori** —
  template × reasoning strategy × output format × verification — at temperature
  0.3 and max tokens 512. (The planned 32-candidate survey was dropped for a
  pre-declared 4-config portfolio to fit the local compute budget.)
- **Router:** a small, **pure-Python decision tree** (depth 3, ≥12 samples/leaf)
  built from **instruction-text features only** — no reference answer, no
  benchmark label leakage.
- **Systems compared:** best-fixed (chosen on dev), dynamic (router),
  uniform-random, and oracle (non-deployable upper bound) — all derived from the
  **same** score matrix.

## Slide 3 — Why we can trust the number (pre-registration)

| Discipline | Where it lives |
|---|---|
| Claim frozen before any run | `docs/ROUTER_PLAN.md` |
| Seeded, disjoint split | `results/router/split.json` — search 150 / dev 250 / test 141, seed 42, hash `8ac1735141f0206d` |
| Baseline chosen on **dev only** | `docs/ROUTER_PLAN.md` §6 |
| Test set = measurement only | `docs/ROUTER_PLAN.md` §6 |
| Decision rule predeclared | positive / inconclusive / negative (§7) |
| Session authorization gate | `docs/authorization.md` §26 |

This is the difference between "we got a number" and "we committed to a number
before we looked".

## Slide 4 — Dataset and split

- Only `data/raw/ifeval.jsonl` is used: the **541-task official IFEval
  evaluation set**; no official train split exists locally.
- We therefore build an **internal holdout**, deterministic under seed 42:
  - **search 150** — the run's **dev** set is the first 70 of these (§26.4),
  - **dev 250** — defined in the manifest but **not used** by the reduced run,
  - **test 141** — held out until the very end.
- The manifest (`results/router/split.json`) pins the assignment so it cannot be
  re-rolled to flatter a result.

## Slide 5 — Method (frozen, per `docs/ROUTER_PLAN.md` + §26.4)

1. Freeze a **4-configuration portfolio a priori** (`docs/authorization.md`
   §26.4) — no cherry-picking after seeing scores.
2. Score all 4 on **dev = first 70 `search` tasks** (cache-backed, resumable).
3. Pick the single **best-fixed** configuration by dev accuracy.
4. Train the depth-3 decision tree on the **same 4 × 70** matrix.
5. Score the 4 configurations on **all 141 `test` tasks** and evaluate every
   system from that one matrix.

## Slide 6 — Statistics (predeclared)

- **Primary:** 95% **paired bootstrap** CI (10,000 replicates, unit = question)
  on `accuracy_dynamic − accuracy_best_fixed`.
- **Secondary:** exact **McNemar** test; win/loss/tie counts.
- Verdict rule: positive iff CI lower bound > 0; inconclusive iff CI straddles 0;
  negative iff point estimate ≤ 0 or CI upper bound ≤ 0.

## Slide 7 — Result (honest, artifact-backed)

| Item | Artifact | State |
|---|---|---|
| Frozen plan | `docs/ROUTER_PLAN.md` | present |
| Seeded split | `results/router/split.json` | present |
| Candidate pool | `results/router/candidate_pool.json` | **produced** (4 a-priori) |
| Trained router | `results/router/router.json` | **produced** |
| Held-out report | `results/router/router_report.json` | **produced** |
| Evidence page | `#/router` | live — shows **EXECUTED / INCONCLUSIVE** |

| System | Test accuracy (n=141) |
|---|---|
| Best-fixed (`template_v4_minimal…`) | 0.2908 |
| Dynamic (router) | **0.2979** |
| Uniform-random | 0.3617 |
| Oracle (upper bound) | 0.4894 |

**Difference +0.0071; 95% CI [-0.0638, +0.0780]; McNemar p = 1.0000; W/L/T
15/14/112. Verdict INCONCLUSIVE.** Note honestly: the dev-selected config was the
*worst* of the four on test (v1 scored 0.3546), so dev selection on 70 tasks did
not generalize; random's 0.3617 reflects sampling luck. Oracle 0.4894 shows real
headroom remains.

## Slide 8 — Engineering deliverables

| Item | Evidence |
|---|---|
| Full suite green | `pytest -q --ignore=tests/repo/test_evaluation.py` → **1202 passed**, 4 pre-existing warnings |
| Routing modules | `src/evoagent/routing/{features,pool,classifier,router,report,demo_app}.py` |
| New routing tests | `tests/routing/` (49), `tests/experiments/test_router_driver.py` (21) |
| Gate + split tooling | `scripts/run_router_experiment.py`, `scripts/create_ifeval_split.py` |
| Dashboard evidence page | `GET /api/router`, `#/router` (`frontend/src/pages/RouterPage.tsx`) |
| Frontend tests | `npm --prefix frontend test` → **27 passed** |
| Drift guard | test counts pinned across 6 docs (`tests/dashboard/test_content.py`) |

## Slide 9 — Live demo script

One command starts both servers (loads `.env`; Ctrl+C stops both):

```bash
cd /home/haripatel07/Documents/College/Sem_7/Project/evoagent
./scripts/demo_review3.sh
#   Evidence dashboard : http://localhost:8765/#/router
#   Live demo          : http://localhost:8770
```

If you prefer separate terminals:

```bash
# 1. Evidence (offline, authoritative) — say: "read-only, GET-only"
python -m evoagent.dashboard.api_server        # 8765; GET /api/router -> EXECUTED / INCONCLUSIVE

# 2. Live demo (network; Groq gpt-oss-20b) — say: "this is a demo, not evidence"
set -a; . ./.env; set +a
python -m evoagent.routing.demo_app            # 8770
```

**Run order (about 4 minutes).**

1. `http://localhost:8765/#/router` — show the honest result: best-fixed
   0.2908, dynamic 0.2979, CI straddles zero, verdict **INCONCLUSIVE**. This is
   the evidence; it reads `results/router/*.json`.
2. `http://localhost:8770` — **benchmark mode**: pick a task, click *Route only*,
   and read the decision path (feature, threshold, chosen config). Then *Compare*
   to run fixed vs routed on that single task. Say plainly: per-task outcomes are
   mixed, which is exactly why the aggregate is inconclusive.
3. **custom mode** — type a fresh instruction (e.g. *"Answer in exactly 12
   words: why is the sky blue?"*), route, and run it live.

**If the network or key fails:** benchmark tasks already used are served from
the local cache and labelled **CACHED REPLAY**; the dashboard is fully offline,
so the evidence story does not depend on the live call. Never present replay or
the demo as evidence.

## Slide 10 — Conclusions

- ConfigRouter turns "tune one configuration" into "route to the best
  configuration per instruction", with a deployable, white-box router.
- The evidence protocol was pre-registered, and the measured outcome is
  **inconclusive**: +0.0071 accuracy with a CI that includes zero. We report it
  as-is rather than tuning on test.
- The engineering (routing code, tests, gate, split, dashboard page) is complete
  and the experiment has been executed; the effect is not established at n=141
  with a 1.5B model and a 70-task dev set.

---

## Anticipated questions — truthful answers

**"What's the accuracy improvement?"** — +0.0071 (0.2908 → 0.2979 on 141 held-out
tasks), 95% CI [-0.0638, +0.0780], McNemar p = 1.0000. The effect is
**inconclusive**, not established. Random scored 0.3617 and oracle 0.4894, so
there is headroom but the router did not capture it.

**"Isn't choosing the baseline from dev cheating?"** — No: dev is disjoint from
test, the baseline is fixed before test is scored, and the bootstrap is paired on
the same questions.

**"Why a hand-written decision tree instead of sklearn?"** — Keeps the router
dependency-free, inspectable, and auditable; depth 3 is legible in a viva.

**"Could the router leak the answer?"** — No: features come from instruction text
only; the reference answer never reaches the router.

**"Why IFEval?"** — Verifiable, programmatic constraint checkers make the target
objective — no LLM-as-judge.

**"Why did random beat both?"** — The dev-selected fixed config (`v4_minimal`)
turned out to be the *worst* of the four on test, so dev selection on only 70
tasks did not generalize; random's 0.3617 is a single seeded draw at n=141 and is
noisy. This is precisely why the predeclared verdict is INCONCLUSIVE rather than
positive.

**"What if the router loses?"** — We report it. A negative result under a frozen
protocol is still a valid, honest finding.

## Before you present — verification checklist

```bash
pytest -q --ignore=tests/repo/test_evaluation.py          # 1202 passed
npm --prefix frontend test                                # 27 passed
python -m pytest tests/dashboard -q                       # drift guard green
python -m evoagent.dashboard.api_server                   # GET /api/router
```
