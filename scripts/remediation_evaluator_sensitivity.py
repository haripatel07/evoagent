"""Task 3b — offline evaluator sensitivity artifact (v1 vs v2).

Re-scores the 355 real model outputs that the 2026-10-08 audit mapped out of
``results/research_cache.json`` (see
``results/final/real_world_audit/probes/output_quality_scan.json``) with
both the shipped scorer (``Evaluator``, v1) and the versioned successor
(``EvaluatorV2``, v2), and writes a MEASURED/DERIVED artifact under
``results/final/real_world_audit/remediation/``.

Hard constraints, all honoured here:
  * no provider call, no network, no model pull, no authorization gate;
  * no historical ``result.json`` / ``failure.json`` / ``config.json`` /
    ``state.json`` / cache file is read for mutation or written;
  * v1 is never modified, so the historical record is untouched — this
    script only re-scores *copied strings* from an audit probe;
  * every counterfactual number is labelled DERIVED.
"""

from __future__ import annotations

import json
import pathlib
from collections import defaultdict

from evoagent.agents.executor import AgentExecutionResult
from evoagent.benchmarks.loader import load_benchmark
from evoagent.evaluation.evaluator import Evaluator
from evoagent.evaluation.evaluator_v2 import (
    KNOWN_LIMITATIONS,
    SCORER_VERSION,
    EvaluatorV2,
)

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCAN = ROOT / "results/final/real_world_audit/probes/output_quality_scan.json"
OUT_DIR = ROOT / "results/final/real_world_audit/remediation"

T6_TASKS = {
    "instr_001",
    "reas_001",
    "struct_001",
    "ver_001",
    "plan_001",
    "code_001",
}

AGENT_ID = "offline-sensitivity"

V1 = Evaluator()
V2 = EvaluatorV2()


def _score(scorer, task, output: str, success: bool) -> tuple[float, bool]:
    result = scorer.evaluate(
        execution_result=AgentExecutionResult(
            agent_id=AGENT_ID,
            task_id=task.id,
            output=output,
            success=success,
        ),
        task=task,
    )
    return result.score, result.correct


def _reason_v2_zero(task, output: str) -> str:
    """Explain why v2 still scored an output 0, from the contract itself."""

    scoring = task.scoring
    mode = scoring.mode if scoring else "exact"

    if not output.strip():
        return "empty output"

    if mode == "json_keys":
        return (
            "json_keys: output still does not parse as a JSON object after "
            "fence stripping and {...} extraction"
        )

    if mode == "contains":
        return (
            "contains: a required token is genuinely absent from the output "
            "(not a formatting problem)"
        )

    if mode == "accepted":
        return (
            "accepted: no alias matches the whole answer or its first line, "
            "so an explanatory sentence or a differently worded but correct "
            "answer still scores 0"
        )

    return "exact: cleaned strings differ"


def main() -> int:
    rows = json.loads(SCAN.read_text(encoding="utf-8"))
    tasks = {task.id: task for task in load_benchmark("benchmarks/research_tasks.yaml")}

    per_task: dict[str, dict] = {}
    sums = defaultdict(lambda: {"n": 0, "v1": 0.0, "v2": 0.0, "full_v1": 0, "full_v2": 0})
    remaining_fns: list[dict] = []
    closed_fns: list[dict] = []
    regressions: list[dict] = []
    unrescorable: list[dict] = []

    for row in rows:
        task_id = row["task"]
        task = tasks[task_id]
        output = row["output"]
        success = True

        v1_score, v1_correct = _score(V1, task, output, success)
        v2_score, v2_correct = _score(V2, task, output, success)

        assert abs(v1_score - row["score"]) < 1e-9, (
            f"v1 re-score disagrees with the audit probe for {task_id}: "
            f"{v1_score} vs {row['score']}"
        )

        bucket = sums[task_id]
        bucket["n"] += 1
        bucket["v1"] += v1_score
        bucket["v2"] += v2_score
        bucket["full_v1"] += int(v1_correct)
        bucket["full_v2"] += int(v2_correct)

        if v1_correct and not v2_correct:
            regressions.append(
                {"task": task_id, "output": output, "v1": v1_score, "v2": v2_score}
            )
        if not v1_correct and v2_correct:
            closed_fns.append(
                {
                    "task": task_id,
                    "mode": task.scoring.mode if task.scoring else "exact",
                    "output": output,
                    "v1": v1_score,
                    "v2": v2_score,
                }
            )
        if not v2_correct:
            entry = {
                "task": task_id,
                "mode": task.scoring.mode if task.scoring else "exact",
                "output": output,
                "v1": v1_score,
                "v2": v2_score,
            }
            entry["reason"] = _reason_v2_zero(task, output)
            remaining_fns.append(entry)
            if not output.strip():
                unrescorable.append(entry)

    for task_id, bucket in sorted(sums.items()):
        per_task[task_id] = {
            "n": bucket["n"],
            "mode": tasks[task_id].scoring.mode if tasks[task_id].scoring else "exact",
            "v1_mean": round(bucket["v1"] / bucket["n"], 4),
            "v2_mean": round(bucket["v2"] / bucket["n"], 4),
            "delta": round((bucket["v2"] - bucket["v1"]) / bucket["n"], 4),
            "v1_full_credit": bucket["full_v1"],
            "v2_full_credit": bucket["full_v2"],
            "v1_fn": bucket["n"] - bucket["full_v1"],
            "v2_fn": bucket["n"] - bucket["full_v2"],
        }

    total_n = len(rows)
    v1_sum = sum(b["v1"] for b in sums.values())
    v2_sum = sum(b["v2"] for b in sums.values())
    v1_mean = v1_sum / total_n
    v2_mean = v2_sum / total_n

    t6_rows = [r for r in rows if r["task"] in T6_TASKS]
    t6_v1 = 0.0
    t6_v2 = 0.0
    for row in t6_rows:
        task = tasks[row["task"]]
        t6_v1 += _score(V1, task, row["output"], True)[0]
        t6_v2 += _score(V2, task, row["output"], True)[0]
    t6_n = len(t6_rows)

    payload = {
        "artifact": "evaluator_sensitivity_v1_vs_v2",
        "generated": "2026-10-09",
        "labels": {
            "per_output_scores": "MEASURED (re-scored offline with both scorers)",
            "means_and_deltas": "DERIVED (arithmetic over the measured scores)",
            "constructed_cases": "MEASURED (constructed inputs from audit report 2)",
        },
        "scorers": {
            "v1": "evoagent.evaluation.evaluator.Evaluator (shipped, format-sensitive)",
            "v2": f"evoagent.evaluation.evaluator_v2.EvaluatorV2 (scorer_version={SCORER_VERSION})",
            "v1_modified": False,
            "historical_artifacts_recomputed": False,
        },
        "inputs": {
            "mapped_real_outputs": str(SCAN.relative_to(ROOT)),
            "n_outputs": total_n,
            "source_of_outputs": (
                "results/research_cache.json (780 entries) + "
                "results/final/e0_calibration/e0_cache.json (12 entries); "
                "355 outputs were mapped to (task, genome) pairs by the audit's "
                "cache-key reconstruction (probes/cache_mapping_report.txt)"
            ),
            "benchmark": "benchmarks/research_tasks.yaml (18 tasks)",
        },
        "overall": {
            "n": total_n,
            "v1_mean": round(v1_mean, 4),
            "v2_mean": round(v2_mean, 4),
            "delta": round(v2_mean - v1_mean, 4),
            "v1_full_credit": sum(p["v1_full_credit"] for p in per_task.values()),
            "v2_full_credit": sum(p["v2_full_credit"] for p in per_task.values()),
            "v1_false_negatives": sum(p["v1_fn"] for p in per_task.values()),
            "v2_false_negatives": sum(p["v2_fn"] for p in per_task.values()),
            "false_negatives_closed": len(closed_fns),
            "false_positive_regressions": len(regressions),
        },
        "t6_subset": {
            "n": t6_n,
            "v1_mean": round(t6_v1 / t6_n, 4),
            "v2_mean": round(t6_v2 / t6_n, 4),
            "delta": round((t6_v2 - t6_v1) / t6_n, 4),
        },
        "per_task": per_task,
        "closed_false_negatives": closed_fns,
        "remaining_false_negatives": remaining_fns,
        "unrescorable_outputs": unrescorable,
        "known_limitations": list(KNOWN_LIMITATIONS),
        "caveats": [
            "v2 is NOT the default scorer; every historical artifact is v1 and is never recomputed.",
            "The delta is a counterfactual (DERIVED): what the same outputs would have scored under v2.",
            "No significance test is implied; this measures scoring sensitivity, not model quality.",
            "v2 does not close the ver_003 'contains' negation channel - see known_limitations.",
        ],
    }

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    json_path = OUT_DIR / "02_evaluator_sensitivity.json"
    json_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    lines: list[str] = []
    lines.append("# 02 — Evaluator sensitivity: shipped v1 vs versioned v2")
    lines.append("")
    lines.append("**Generated:** 2026-10-09  ")
    lines.append("**Labels:** per-output scores MEASURED; means/deltas DERIVED  ")
    lines.append("**Provider calls:** 0  **Model pulls:** 0  **Authorization gates opened:** 0  ")
    lines.append("**Historical artifacts recomputed/modified:** none")
    lines.append("")
    lines.append("## 1. What was done")
    lines.append("")
    lines.append(
        "The 355 real model outputs that the 2026-10-08 audit mapped out of "
        "`results/research_cache.json` (780 entries) and "
        "`results/final/e0_calibration/e0_cache.json` (12 entries) were "
        "re-scored offline with two scorers:"
    )
    lines.append("")
    lines.append("| Scorer | Module | Status |")
    lines.append("|---|---|---|")
    lines.append("| **v1 (shipped)** | `evoagent.evaluation.evaluator.Evaluator` | frozen; still the default in every runner; produced every historical artifact |")
    lines.append("| **v2 (new)** | `evoagent.evaluation.evaluator_v2.EvaluatorV2` | format-tolerant successor; must be selected explicitly; stamps `scorer_version=\"v2\"` on every result |")
    lines.append("")
    lines.append(
        "v1 was **not** modified. v2 is a new module, so E0–E15 and E16 "
        "numbers remain exactly as recorded."
    )
    lines.append("")
    lines.append("## 2. Headline result (DERIVED)")
    lines.append("")
    lines.append("| Slice | n | v1 mean | v2 mean | Delta |")
    lines.append("|---|---|---|---|---|")
    lines.append(
        f"| All mapped real outputs | {total_n} | {v1_mean:.4f} | {v2_mean:.4f} | "
        f"**{v2_mean - v1_mean:+.4f}** |"
    )
    lines.append(
        f"| T6 subset (the set every ablation ran) | {t6_n} | "
        f"{t6_v1 / t6_n:.4f} | {t6_v2 / t6_n:.4f} | "
        f"**{(t6_v2 - t6_v1) / t6_n:+.4f}** |"
    )
    lines.append("")
    lines.append(
        f"Full-credit count rises from **{payload['overall']['v1_full_credit']}** "
        f"to **{payload['overall']['v2_full_credit']}**; "
        f"false negatives fall from **{payload['overall']['v1_false_negatives']}** "
        f"to **{payload['overall']['v2_false_negatives']}** "
        f"({len(closed_fns)} closed, {len(regressions)} regressions)."
    )
    lines.append("")
    lines.append("## 3. Per-task detail (MEASURED / DERIVED)")
    lines.append("")
    lines.append("| Task | Mode | n | v1 mean | v2 mean | Delta | v1 FN | v2 FN |")
    lines.append("|---|---|---|---|---|---|---|---|")
    for task_id in sorted(per_task, key=lambda t: -per_task[t]["delta"]):
        p = per_task[task_id]
        lines.append(
            f"| `{task_id}` | {p['mode']} | {p['n']} | {p['v1_mean']:.4f} | "
            f"{p['v2_mean']:.4f} | {p['delta']:+.4f} | {p['v1_fn']} | {p['v2_fn']} |"
        )
    lines.append("")
    lines.append("## 4. Constructed adversarial cases (MEASURED)")
    lines.append("")
    lines.append(
        "Inputs are verbatim from audit report 2 §2/§3. Both scorers are "
        "shown so v1's frozen behaviour is visible."
    )
    lines.append("")
    lines.append("| Task | Constructed output | v1 | v2 | v2 verdict |")
    lines.append("|---|---|---|---|---|")
    constructed = [
        ("ver_003", "TRUE because a> b so b is largest, and the claim is not false.", "still 1.0 — residual contract gap"),
        ("ver_003", "This answer mentions nothing about the function but the word false...", "still 1.0 — residual contract gap"),
        ("instr_003", "I used a maple tree and a brightly lit clockwise path.", "0.0 — closed"),
        ("struct_003", '{"host": "db-primary", "port": "5432"}', "0.5 — port no longer matches; never full credit"),
    ]
    for task_id, output, verdict in constructed:
        task = tasks[task_id]
        s1, _ = _score(V1, task, output, True)
        s2, _ = _score(V2, task, output, True)
        lines.append(
            f"| `{task_id}` | `{output}` | {s1:.4f} | {s2:.4f} | {verdict} |"
        )
    lines.append("")
    lines.append("## 5. False negatives closed by v2 (MEASURED)")
    lines.append("")
    lines.append(f"{len(closed_fns)} of the {payload['overall']['v1_false_negatives']} v1 false negatives are closed:")
    lines.append("")
    lines.append("| Task | Output (truncated) | v1 | v2 |")
    lines.append("|---|---|---|---|")
    for entry in closed_fns[:40]:
        snippet = entry["output"].replace("\n", "\\n")
        if len(snippet) > 70:
            snippet = snippet[:67] + "..."
        lines.append(
            f"| `{entry['task']}` | `{snippet}` | {entry['v1']:.4f} | {entry['v2']:.4f} |"
        )
    if len(closed_fns) > 40:
        lines.append(f"| … | ({len(closed_fns) - 40} more, see the JSON artifact) | | |")
    lines.append("")
    lines.append("## 6. False negatives that remain under v2, with reasons")
    lines.append("")
    reason_counts: dict[str, int] = defaultdict(int)
    for entry in remaining_fns:
        reason_counts[entry["reason"]] += 1
    lines.append("| Reason | Count |")
    lines.append("|---|---|")
    for reason, count in sorted(reason_counts.items(), key=lambda kv: -kv[1]):
        lines.append(f"| {reason} | {count} |")
    lines.append("")
    lines.append("Representative remaining false negatives (verbatim):")
    lines.append("")
    for entry in remaining_fns[:15]:
        snippet = entry["output"].replace("\n", "\\n")
        if len(snippet) > 90:
            snippet = snippet[:87] + "..."
        lines.append(f"- `{entry['task']}` → `{snippet}`")
    lines.append("")
    lines.append("## 7. Unrescorable outputs")
    lines.append("")
    if unrescorable:
        lines.append(f"{len(unrescorable)} output(s) are empty and cannot be scored by either version:")
        for entry in unrescorable:
            lines.append(f"- `{entry['task']}` (empty string)")
    else:
        lines.append(
            "**None.** Every one of the 355 mapped outputs is a non-empty "
            "string that both scorers can at least attempt; 0 outputs are "
            "unrescorable. Outputs whose model call *failed* never reached "
            "this set — they are recorded as `failure.json` in the experiment "
            "artifacts, not here."
        )
    lines.append("")
    lines.append("## 8. What v2 deliberately does not fix")
    lines.append("")
    for limitation in KNOWN_LIMITATIONS:
        lines.append(f"- {limitation}")
    lines.append("")
    lines.append("## 9. Caveats")
    lines.append("")
    for caveat in payload["caveats"]:
        lines.append(f"- {caveat}")
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append(
        "Machine-readable twin: "
        "[`02_evaluator_sensitivity.json`](02_evaluator_sensitivity.json)."
    )
    lines.append("")

    md_path = OUT_DIR / "02_evaluator_sensitivity.md"
    md_path.write_text("\n".join(lines), encoding="utf-8")

    print(f"wrote {json_path.relative_to(ROOT)} ({json_path.stat().st_size} bytes)")
    print(f"wrote {md_path.relative_to(ROOT)} ({md_path.stat().st_size} bytes)")
    print(
        f"n={total_n} v1={v1_mean:.4f} v2={v2_mean:.4f} delta={v2_mean - v1_mean:+.4f} "
        f"closed={len(closed_fns)} regressions={len(regressions)} "
        f"remaining={len(remaining_fns)} unrescorable={len(unrescorable)}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
