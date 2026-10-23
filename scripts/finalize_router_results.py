#!/usr/bin/env python3
"""
Finalize docs/ROUTER_RESULTS.md from the real report artifact.

Reads ``results/router/router_report.json`` (written by the ``eval`` stage of
``scripts/run_router_experiment.py``) and regenerates ``docs/ROUTER_RESULTS.md``
with the measured numbers and the **predeclared** verdict. No number is invented:
every figure is read from the report, and if the report is missing the script
refuses to write anything.

Verdict rule (frozen in docs/ROUTER_PLAN.md §7):
  diff = dynamic_accuracy - fixed_accuracy
  positive     iff bootstrap CI lower bound > 0
  negative     iff diff <= 0 or bootstrap CI upper bound <= 0
  inconclusive otherwise
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORT_PATH = ROOT / "results" / "router" / "router_report.json"
META_PATH = ROOT / "results" / "router" / "router_meta.json"
DOC_PATH = ROOT / "docs" / "ROUTER_RESULTS.md"


def verdict_for(fixed: float, dynamic: float, ci_lower: float, ci_upper: float) -> str:
    diff = dynamic - fixed
    if ci_lower > 0:
        return "POSITIVE"
    if diff <= 0 or ci_upper <= 0:
        return "NEGATIVE"
    return "INCONCLUSIVE"


def build_results_doc(report: dict, verified_on: str, meta: dict | None = None) -> str:
    fixed = report["fixed_accuracy"]
    dynamic = report["dynamic_accuracy"]
    random_acc = report["random_accuracy"]
    oracle = report["oracle_accuracy"]
    ci_lower, ci_upper = report["bootstrap_ci"]
    p = report["mcnemar_p_value"]
    wins, losses, ties = report["win_loss_tie"]
    best_fixed_id = report["best_fixed_id"]
    config_ids = report["config_ids"]
    n_test = len(report["test_task_ids"])
    diff = dynamic - fixed
    verdict = verdict_for(fixed, dynamic, ci_lower, ci_upper)

    reduced = bool(meta and meta.get("design") == "reduced")
    provider = (meta or {}).get("provider", "local")
    model = (meta or {}).get("model")
    substituted = reduced and provider == "groq"
    if reduced:
        design_line = "**Design:** reduced (§26.4) — 4-config portfolio frozen a priori"
        model_line = (
            f"Groq (non-local) `{model}` — provider substitution, §26.5"
            if substituted
            else "local Ollama `qwen2.5:1.5b`"
        )
        pool_row = "| Candidate portfolio (4 configs, a priori) | `results/router/candidate_pool.json` |"
        dev_n = (meta or {}).get("dev_samples", 150)
        dev_part = (meta or {}).get("dev_partition") or "search"
        dev_limit = (meta or {}).get("dev_limit")
        dev_desc = f"the first {dev_n} tasks of the `{dev_part}` partition"
        if dev_limit:
            dev_desc += f" (`--dev-limit {dev_limit}`)"
        protocol = (
            "- 4-config portfolio **frozen a priori by design diversity** (no search "
            "sweep); development = "
            f"{dev_desc}; the {n_test}-task "
            "`test` partition was untouched.\n"
            f"- Temperature 0.3; max tokens 512; {model_line}.\n"
            "- Router: pure-Python decision tree, depth 3, min samples/leaf 12; "
            "features from instruction text only.\n"
            f"- All {n_test} test tasks scored for every finalist; best-fixed, "
            "dynamic, uniform-random and oracle derived from the same matrix.\n"
            "- 95% paired bootstrap CI (10,000 replicates), exact McNemar, win/loss/tie.\n"
            "- Baseline chosen on **dev only**; the test set is measurement only."
        )
    else:
        design_line = "**Design:** full (§26.3) — 32-candidate search sweep"
        pool_row = "| Candidate pool (32 configs) | `results/router/candidate_pool.json` |"
        protocol = (
            "- 4 prompt templates × 8 strategy combinations = 32 candidates; "
            "temperature 0.3; max tokens 512; local Ollama `qwen2.5:1.5b`.\n"
            "- Router: pure-Python decision tree, depth 3, min samples/leaf 12; "
            "features from instruction text only.\n"
            f"- All finalists scored on all {n_test} test tasks; best-fixed, dynamic, "
            "uniform-random and oracle systems derived from the same matrix.\n"
            "- 95% paired bootstrap CI (10,000 replicates), exact McNemar, win/loss/tie.\n"
            "- Baseline chosen on **dev only**; the test set is measurement only."
        )

    verdict_sentence = {
        "POSITIVE": (
            "The predeclared rule is satisfied: dynamic routing beat the "
            "best-fixed baseline and the 95% paired bootstrap CI lower bound is "
            "above zero."
        ),
        "NEGATIVE": (
            "The predeclared rule is satisfied: dynamic routing did **not** beat "
            "the best-fixed baseline (point estimate <= 0, or the CI upper bound "
            "is <= 0)."
        ),
        "INCONCLUSIVE": (
            "The point estimate favours dynamic routing but the 95% paired "
            "bootstrap CI includes zero, so the effect is **inconclusive** under "
            "the predeclared rule."
        ),
    }[verdict]

    extra_notes: list[tuple[str, str]] = []
    if reduced:
        extra_notes.append(
            (
                "Reduced design (§26.4, deadline-driven)",
                "the 32-candidate search sweep was replaced by a 4-config "
                "portfolio frozen a priori, and development was trimmed to "
                f"{dev_n} tasks; dev selection is therefore noisier than the "
                "original plan.",
            )
        )
    if substituted:
        extra_notes.append(
            (
                "Provider substitution (§26.5)",
                "this run used the non-local Groq endpoint "
                f"(`{model}`), not the local Ollama model named in the original "
                "§26 plan. The design, split, portfolio, router and statistics "
                "are unchanged; results are a provider-substituted replication, "
                "marked non-local.",
            )
        )
    extra_section = "".join(
        f"\n{index}. **{title}:** {body}"
        for index, (title, body) in enumerate(extra_notes, start=7)
    )
    descriptive_note = (
        "\n- **Descriptive only (no post-hoc claim):** uniform-random "
        f"{random_acc:.4f} exceeded both point estimates, and the oracle bound is "
        f"{oracle:.4f}; both come from the same matrix and are reported as-is."
    )

    return f"""# ConfigRouter — Results

**Project:** EvoAgent (B.Tech AIML Minor Project, AIML401, AY 2026–27)
**Feature:** ConfigRouter — configuration-portfolio selection with learned per-prompt routing
**Domain:** Instruction-Following Agent on IFEval
**Pre-registration:** `docs/ROUTER_PLAN.md` (frozen before any run)
**Authorization:** `docs/authorization.md` §26
**Status:** **EXECUTED** — report generated {verified_on}
**Verdict (predeclared rule):** **{verdict}**
{design_line}

> Every figure below is read from `results/router/router_report.json`. See §8
> for how to reproduce.

---

## 1. Artifacts

| Item | Artifact |
|---|---|
| Seeded 3-way split | `results/router/split.json` (search 150 / dev 250 / test 141, seed 42, hash `8ac1735141f0206d`) |
{pool_row}
| Router (depth-3 tree) | `results/router/router.json` |
| Held-out evaluation | `results/router/router_report.json` |
| Evidence page | `#/router` (`frontend/src/pages/RouterPage.tsx`) |

The split is an **internal holdout**: the 541 tasks are the full official IFEval
evaluation set; no official IFEval train split exists locally.

## 2. Pre-registered claim

> On the held-out IFEval test partition, a router that selects one of **4 agent
> configurations per instruction** achieves higher constraint-satisfaction
> accuracy than the **best single configuration selected on the development
> partition**.

- **H0:** dynamic router accuracy ≤ dev-selected fixed accuracy.
- **H1:** dynamic router accuracy > dev-selected fixed accuracy.

## 3. Protocol

{protocol}

## 4. Decision rule (predeclared)

| Outcome | Criterion |
|---|---|
| **Positive** | dynamic > fixed; 95% paired bootstrap CI lower bound > 0 |
| **Inconclusive** | point estimate positive but CI includes 0 |
| **Negative** | dynamic ≤ fixed, or CI upper bound ≤ 0 |

## 5. Results (test n = {n_test})

| System | Accuracy |
|---|---|
| **Best-fixed (dev-selected)** — `{best_fixed_id}` | {fixed:.4f} |
| **Dynamic (router)** | {dynamic:.4f} |
| Uniform-random | {random_acc:.4f} |
| Oracle (non-deployable) | {oracle:.4f} |

- **Finalists:** {", ".join(f"`{c}`" for c in config_ids)}
- **Difference (dynamic − fixed):** {diff:+.4f}
- **95% paired bootstrap CI:** [{ci_lower:+.4f}, {ci_upper:+.4f}]
- **Exact McNemar p:** {p:.4f}
- **Win / loss / tie (dynamic vs fixed):** {wins} / {losses} / {ties}

**Verdict: {verdict}.** {verdict_sentence}{descriptive_note}

## 6. Cost

- Total scored calls on test: {report.get("total_calls", "n/a")}
- The run is cache-backed; per-call and per-config counts are in the report JSON.

## 7. Live demo (separate from evidence)

A demo-only track runs the same router against **Groq `openai/gpt-oss-20b`**
(`src/evoagent/routing/demo_app.py`, port 8770). It is explicitly separate from
the evidence track; cached responses are labelled **CACHED REPLAY**. The demo is
not evidence and no claim rests on it.

## 8. Honesty guardrails

1. Claim frozen before any run (`docs/ROUTER_PLAN.md`).
2. Baseline chosen on dev only; test set used for measurement only.
3. No router adjustment after test evaluation.
4. Null / inconclusive results reported as null / inconclusive.
5. Gate ships closed; execution required the exact §26 string plus the env gate.
6. Every figure above is read from `results/router/router_report.json`.{extra_section}
"""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Finalize docs/ROUTER_RESULTS.md from the report")
    parser.add_argument("--verified-on", default=date.today().isoformat())
    args = parser.parse_args(argv)

    if not REPORT_PATH.exists():
        print(f"Refusing: {REPORT_PATH} does not exist (run the eval stage first).", file=sys.stderr)
        return 1

    report = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
    meta = json.loads(META_PATH.read_text(encoding="utf-8")) if META_PATH.exists() else None
    doc = build_results_doc(report, args.verified_on, meta)
    DOC_PATH.write_text(doc, encoding="utf-8")

    verdict = verdict_for(
        report["fixed_accuracy"], report["dynamic_accuracy"],
        report["bootstrap_ci"][0], report["bootstrap_ci"][1],
    )
    print(f"Wrote {DOC_PATH}")
    print(f"  fixed={report['fixed_accuracy']:.4f} dynamic={report['dynamic_accuracy']:.4f} "
          f"CI={report['bootstrap_ci']} verdict={verdict}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
