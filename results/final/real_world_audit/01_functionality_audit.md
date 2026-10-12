# Report 1 — Functionality Audit (Phase 1)

**Scope:** does every component of EvoAgent actually work when a real user invokes it today?
**Method:** 11 offline probes (`probes/phase1_components.py` → `probes/phase1_components.json`), one headless-browser
render pass over all 7 dashboard routes, one isolated CLI end-to-end run, and two full test-suite runs.
**Call budget:** 0 provider calls. No historical `result.json` was modified.

Evidence labels used throughout: **MEASURED** = produced by a probe I ran in this audit;
**OBSERVED** = read directly from an existing artifact; **INFERRED** = reasoning from those two.

---

## 1. Component verdict table

Source: `probes/phase1_components.json` (11/11 rows reproduced below).

| # | Component | Action exercised | Expected | Actual | Verdict |
|---|---|---|---|---|---|
| 1 | Python package import | `import evoagent` + 8 submodules | all succeed | imported `evoagent` + 8 submodules | **PASS** |
| 2 | Benchmark loading | `load_research_benchmark()` | 18 tasks, 6 categories | T18 = 18 tasks / 6 categories; review1 = 5 | **PASS** |
| 3 | Genome creation | valid genome + empty-prompt genome | built / rejected | built; empty prompt rejected via `ValidationError` | **PASS** |
| 4 | Population creation | `PopulationFactory(seed=42).create(4)` | 4 individuals | 4 individuals, temps `[0.22, 0.24, 0.59]` | **PASS** |
| 5 | Evaluator | 5 scoring-contract probes | contracts behave as documented | 5/5 contracts behave | **PASS** |
| 6 | Fitness calculation | empty / all-correct / half | 0.0 / 1.0 / 0.5 | 0.0 / 1.0 / 0.5 | **PASS** |
| 7 | Evolution loop | `ExperimentRunner(mock, pop=4, gens=3)` | 3 generations, fitness in [0,1] | 3 generations `[(0,0.0),(1,0.0),(2,0.8)]`, best 0.80 over 5 tasks | **PASS** |
| 8 | Result persistence | `ExperimentRunner.save_result(...)` | JSON written with `generations` block | wrote 297-byte JSON, keys `['generations']` | **PASS** (see §3 caveat) |
| 9 | Experiment artifact loading | `ExperimentRegistry.discover()` + `get('e15_ten_gen')` | matches raw `result.json` | 28 artifacts; `e15` best = 0.8333333333333334 | **PASS** |
| 10 | Dashboard API | GET 7 list endpoints + 1 detail | all HTTP 200 | `{health,summary,experiments,research-questions,evidence,limitations,system}` = 200, detail = 200 | **PASS** |
| 11 | React frontend build | `dist` mtime vs `src` mtime | bundle newer than every source file | bundle `index-CMFDIrph.js` **older** than `frontend/src/pages/OverviewPage.tsx` | **FAIL** |

**Score: 10/11 PASS, 1 FAIL.**

---

## 2. The single functional failure: stale frontend bundle

**MEASURED.**

```
frontend/dist/assets/index-CMFDIrph.js   built 2026-10-06 14:25
frontend/src/pages/OverviewPage.tsx      edited 2026-10-06 18:17
```

The shipped bundle still contains the pre-E16-execution strings
(`"E16 blocked by design"`, `"second model not installed"`), while the TypeScript
source now carries the corrected E16 text. Consequences:

- A reviewer who runs `npm --prefix frontend run build && python -m evoagent.dashboard.api_server`
  (the documented command, README §Running the Dashboard) gets the **correct** UI — that path is fine.
- A reviewer who opens the already-built `frontend/dist` gets **stale E16 status text**.

This is a build-artifact staleness problem, not a code defect. It is still a real
failure of "does the shipped product work as advertised", because `dist/` is committed
and is what a static-served deployment would show.

---

## 3. Isolated CLI end-to-end run

**MEASURED.** Ran the documented deterministic entrypoint in a throwaway workspace:

```
cwd: results/final/real_world_audit/e2e_ws/
cmd: python -m evoagent
out: results/final/real_world_audit/e2e_ws/results/review1_result.json
```

| Check | Result |
|---|---|
| Byte-identical to the pinned historical artifact? | **YES** — md5 `930630393618d801032eec055f37b13f` equals the value pinned in the test suite |
| Historical `results/review1_result.json` modified? | **NO** — mtime unchanged (2026-09-21) |
| Reproducible from a clean cwd? | **YES** |
| Console output sane? | yes — per-generation best/average + final best printed |

**Verdict: the deterministic path is genuinely reproducible and does not touch protected evidence.**

### 3.1 Relative-path write fragility (found and cleaned up)

**MEASURED.** During probing, a `save_result` call made from a `cwd` of `results/`
created a nested duplicate tree:

```
results/results/final/real_world_audit/e2e_ws/audit_run/result.json   (297 bytes)
```

byte-identical (md5 `b12375568ce4c1f2718cfd7b9d826c64`) to `e2e_ws/audit_run/demo_run.json`.
`ExperimentRunner.save_result` (src/evoagent/experiments/runner.py:155) does
`Path(path)` + `mkdir(parents=True)` with **no repository-root guard**, so a relative
path silently nests under whatever the current directory happens to be.

I removed the stray tree; only `results/final/real_world_audit/` contains new files.
This is recorded as a **robustness finding**, not a data-integrity incident — nothing
protected was touched. See Report 9, W-04.

Related and more serious: the same unguarded `rglob("result.json")` discovery in
`src/evoagent/dashboard/registry.py` initially picked up my probe's `result.json`,
inflating the artifact count to **29**. I renamed it to `demo_run.json` and the count
returned to 28. Proven in Report 5, §3.

---

## 4. Test suite

**MEASURED** (three runs):

| Command | Result | Source of claim |
|---|---|---|
| `pytest -q --ignore=tests/repo/test_evaluation.py` (documented in README §Running Tests) | **928 passed** | this audit |
| `pytest -q --import-mode=importlib` (alternate, collects all) | **931 passed** | this audit |
| README §Running Tests text | claims **845** | `README.md` |
| Dashboard `/api/summary → test_suite.passed` | hard-codes **910** | `src/evoagent/dashboard/content.py` |
| `docs/PACKAGE_MANIFEST.md`, `docs/review1_demo.md`, `docs/review1_evidence.md`, `context.md` | claim **910** | those files |

Both documented counts are **stale**. `content.py` even carries
`verified_on: "2026-10-06"` next to the wrong number, so the field reads as a
verified measurement when it is a frozen constant. The `931` vs `928` gap is the
three tests the `--ignore` flag excludes (the documented `tests/repo/test_evaluation.py`
basename collision — a real, pre-existing, honestly documented issue).

**Verdict: the suite passes. The reported test count does not match reality in two places.**

---

## 5. Frontend checks

**MEASURED:**

| Check | Result |
|---|---|
| `npm --prefix frontend run typecheck` | **PASS** (0 errors) |
| `npm --prefix frontend run test` | **23 tests PASS** |
| Hard-coded research numbers in `frontend/src/**` | **NONE found** (only status prose in `OverviewPage.tsx`) |

The frontend correctly delegates all numbers to the API. This is good design: it means
dashboard wrongness originates in `content.py`/`schema.py`, not in the UI layer.

---

## 6. Headless UI render

**MEASURED.** `/usr/bin/chromium --headless` loaded every route and dumped the DOM:

| Route | Rendered real content |
|---|---|
| `/` | yes |
| `#/experiments` | yes — 28 rows including E16 |
| `#/questions` | yes |
| `#/compare` | yes |
| `#/evidence` | yes |
| `#/system` | yes |
| `#/experiments/e15_ten_gen` | yes |

No blank pages, no hydration crash, no missing-route 404. **The UI is functional.**
Its *truthfulness* is a separate question — Report 5.

---

## 7. What a user can and cannot actually do today

**INFERRED** from the probes above plus the driver-gate audit:

| Action | Works? | Basis |
|---|---|---|
| `python -m evoagent` (deterministic review run) | **YES** | §3, byte-identical output |
| `pytest -q --ignore=...` | **YES** | §4, 928 passed |
| `npm run typecheck && npm test` | **YES** | §5 |
| Start dashboard, browse all routes | **YES** | §1 row 10, §6 |
| Read persisted experiment evidence offline | **YES** | §1 row 9, Report 4 workflows 1–3 |
| Re-run E0–E15 with a real model | **NO (by design)** | every driver ships `*_AUTHORIZATION_GRANTED = False`; README §Reproducing says so explicitly |
| Re-run E16 | **NO (by design)** | §24 sheet spent, §25 recovery sheet never typed |
| Pull a second/third model | **NO** | requires explicit user approval per session |
| Use a cloud/paid provider | **NO** | forbidden by validity rules |
| See a freshly built UI from committed `dist/` | **NO** | §2, stale bundle |

---

## 8. Phase 1 conclusion

**The system is functional.** Ten of eleven components behave exactly as documented when
exercised directly, the deterministic path is byte-reproducible in a clean workspace
without touching protected evidence, the test suite passes at a higher count than any
document claims, the frontend typechecks and tests clean, and the dashboard renders
every route.

**Two things do not work as advertised:**

1. **W-01 (functional):** committed `frontend/dist` is stale relative to `frontend/src`
   and still prints pre-E16-execution status text.
2. **W-02 (factual):** the test count reported by `README.md` (845) and by
   `/api/summary.test_suite` (910) are both wrong; the measured value is 928.

Neither is a runtime breakage. Both are "the product tells you something false about
itself", which for an academic-research package is the more dangerous class of defect.

---
*Evidence: `probes/phase1_components.{py,json}`; logs captured in this audit session.
Phase 1 status: COMPLETE.*
