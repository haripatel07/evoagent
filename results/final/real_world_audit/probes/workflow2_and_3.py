"""Phase 5 / Workflows 2 & 3 — offline comparison + dashboard explanation.

Workflow 2: "Compare two existing experiment arms and inspect fitness/diversity."
Workflow 3: "Load a completed experiment and explain what happened, with provenance."

Input : results/final/**/result.json (read only)
Process: direct artifact read + dashboard registry/API read; 0 provider calls.
Writes : results/final/real_world_audit/probes/workflow2_and_3.json
"""
from __future__ import annotations

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "src"))

from evoagent.dashboard.registry import ExperimentRegistry  # noqa: E402


def load(rel: str) -> dict:
    return json.loads((ROOT / "results" / "final" / rel).read_text())


def workflow2() -> dict:
    arms = {
        "control (genes free)": load("e14_ablation/control/result.json"),
        "freeze_verification": load("e14_ablation/freeze_verification/result.json"),
    }
    out = {
        "workflow": "2 — compare two existing arms (E14 control vs freeze_verification)",
        "input": "results/final/e14_ablation/{control,freeze_verification}/result.json",
        "arms": {},
        "delta": {},
    }
    for name, d in arms.items():
        prog = d.get("fitness_progression") or []
        div = [g.get("diversity") for g in prog]
        out["arms"][name] = {
            "status": d.get("status"),
            "task_set": (d.get("configuration") or {}).get("task_set"),
            "seed": (d.get("configuration") or {}).get("seed"),
            "fitness_best": (d.get("fitness") or {}).get("best"),
            "fitness_final_gen_mean": (d.get("fitness") or {}).get("final_generation_mean"),
            "fitness_mean_over_generations": (d.get("fitness") or {}).get("mean_over_generations"),
            "best_by_generation": [g.get("best_fitness") for g in prog],
            "mean_by_generation": [g.get("average_fitness") for g in prog],
            "diversity_by_generation": div,
            "calls_used": (d.get("llm_execution") or {}).get("budget_used_calls"),
            "calls_max": (d.get("llm_execution") or {}).get("budget_max_calls"),
        }
    c, f = out["arms"]["control (genes free)"], out["arms"]["freeze_verification"]
    out["delta"] = {
        "final_gen_mean_control_minus_freeze": (
            (c["fitness_final_gen_mean"] or 0) - (f["fitness_final_gen_mean"] or 0)
        ),
        "mean_over_generations_control_minus_freeze": (
            (c["fitness_mean_over_generations"] or 0)
            - (f["fitness_mean_over_generations"] or 0)
        ),
        "best_equal": c["fitness_best"] == f["fitness_best"],
        "human_reading": (
            "Both arms reached the same best fitness; only the population means differ. "
            "Single seed 42, descriptive only - no causal claim about the gene."
        ),
    }
    return out


def workflow3() -> dict:
    reg = ExperimentRegistry()
    rec = reg.get("e15_ten_gen")
    summary = next(s for s in reg.discover_summaries() if s["id"] == "e15_ten_gen")
    raw = load("e15_ten_gen/result.json")
    prov = {
        "workflow": "3 — load a completed experiment and explain it from the dashboard",
        "input": "GET /api/experiments/e15_ten_gen (registry over results/final/e15_ten_gen/result.json)",
        "what_happened": {
            "experiment": rec["experiment"],
            "batch": rec["batch"],
            "status": rec["status"],
            "task_set": rec["task_set"],
            "task_ids": (raw.get("configuration") or {}).get("task_ids"),
            "population": rec["population"],
            "generations": rec["generations"],
            "seed": rec["seed"],
            "best_fitness": rec["fitness"]["best"],
            "final_generation_mean": rec["fitness"]["final_generation_mean"],
            "calls_used": rec["calls"]["used"],
            "calls_max": rec["calls"]["max"],
        },
        "how_measured": {
            "evaluator": "deterministic scoring contract per task (accepted/contains/json_keys)",
            "fitness": "mean of per-task scores in [0,1]",
            "telemetry": "budget_used_calls / budget_max_calls recorded by the runner",
        },
        "where_number_came_from": {
            "artifact_path": rec["artifact_path"],
            "fitness_sources": rec["fitness_sources"],
            "status_note": summary["status_note"],
            "dashboard_matches_artifact": {
                "status": rec["status"] == raw.get("status"),
                "best_fitness": abs(
                    (rec["fitness"]["best"] or 0) - (raw.get("fitness") or {}).get("best", 0)
                )
                < 1e-9,
                "calls_used": rec["calls"]["used"]
                == (raw.get("llm_execution") or {}).get("budget_used_calls"),
            },
        },
    }
    return prov


def main() -> int:
    payload = {"workflows": [workflow2(), workflow3()]}
    out = pathlib.Path(__file__).with_name("workflow2_and_3.json")
    out.write_text(json.dumps(payload, indent=2))
    print(json.dumps(payload, indent=2))
    print(f"\nwrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
