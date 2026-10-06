"""Read-only discovery of the completed research artifacts.

Discovery is confined to two fixed subtrees of the repository — ``results/final/**``
for the E0–E15 experiment results and ``results/*.json`` for historical top-level
artifacts. Request input is never used to build a filesystem path: an id is only
ever matched against the set discovered here, so traversal is impossible by
construction rather than by sanitization.
"""
from __future__ import annotations

import json
import pathlib
from typing import Optional

from .result_loader import ResultLoader
from .schema import normalize

# The research experiments the dashboard exposes (relative to ``results/final/``).
EXPERIMENT_SUBTREE = "final"
# Historical / frozen artifacts surfaced on the Evidence view only.
HISTORICAL_TOP_LEVEL = (
    "review1_result.json",
    "diagnostic_result.json",
    "phase8_rq1_rq6_infrastructure.json",
    "phase8_rq2_param_sweep.json",
    "phase8_rq3_mutation_rate.json",
    "phase8_rq4_elitism.json",
    "phase8_rq5_popsize.json",
    "real_llm_result.json",
    "research_result.json",
    "smoke_llm_result.json",
)


def _artifact_id(relative_path: str) -> str:
    """Stable, URL-safe id derived from the artifact's directory.

    ``final/e8_preservation_followup2/control_off/result.json`` becomes
    ``e8_preservation_followup2__control_off``.
    """
    relative = relative_path
    if relative.startswith(f"{EXPERIMENT_SUBTREE}/"):
        relative = relative[len(EXPERIMENT_SUBTREE) + 1 :]
    directory = pathlib.PurePosixPath(relative).parent.as_posix()
    if directory in (".", ""):
        return pathlib.PurePosixPath(relative).stem
    return directory.replace("/", "__")


class ExperimentRegistry:
    def __init__(self, loader: Optional[ResultLoader] = None):
        self.loader = loader or ResultLoader()

    # -- discovery ---------------------------------------------------------

    def _experiment_paths(self) -> list[str]:
        root = pathlib.Path(self.loader.dir) / EXPERIMENT_SUBTREE
        if not root.is_dir():
            return []
        paths = [
            str(path.relative_to(self.loader.dir).as_posix())
            for path in sorted(root.rglob("result.json"))
            if path.is_file()
        ]
        return paths

    def discover(self) -> list[dict]:
        """Normalized experiment records, ordered for stable rendering."""
        records = []
        for relative in self._experiment_paths():
            try:
                data = self.loader.load(relative)
            except (OSError, ValueError):
                continue
            record = normalize(_artifact_id(relative), f"results/{relative}", data)
            if record is not None:
                records.append(record)
        records.sort(key=lambda item: _sort_key(item["experiment"], item["id"]))
        return records

    def discover_summaries(self) -> list[dict]:
        """List-view projection: enough for the table, no heavy nested blocks."""
        return [summary_view(record) for record in self.discover()]

    def get(self, artifact_id: str) -> Optional[dict]:
        for record in self.discover():
            if record["id"] == artifact_id:
                return record
        return None

    def historical_artifacts(self) -> list[dict]:
        """Frozen / legacy top-level results, reported as evidence (not experiments)."""
        items = []
        for name in HISTORICAL_TOP_LEVEL:
            try:
                data = self.loader.load(name)
            except (FileNotFoundError, ValueError, OSError):
                continue
            if not isinstance(data, dict):
                continue
            items.append(
                {
                    "id": name[:-5] if name.endswith(".json") else name,
                    "path": f"results/{name}",
                    "status": "available",
                    "kind": _historical_kind(name),
                    "keys": sorted(data.keys())[:8],
                }
            )
        return items

    def read_json(self, relative_path: str) -> Optional[dict]:
        """Load one allowlisted JSON document from the results subtree."""
        try:
            data = self.loader.load(relative_path)
        except (FileNotFoundError, ValueError, OSError):
            return None
        return data if isinstance(data, dict) else None


def _historical_kind(name: str) -> str:
    if name == "review1_result.json":
        return "frozen_review1_result"
    if name.startswith("phase8_"):
        return "mock_only_infrastructure_placeholder"
    if name == "diagnostic_result.json":
        return "diagnostic"
    if name in ("real_llm_result.json", "smoke_llm_result.json"):
        return "cache_only_not_a_live_run"
    return "historical"


def summary_view(record: dict) -> dict:
    """The fields the experiments table needs; heavy blocks stay on the detail route."""
    from .content import note_for

    return {
        "id": record["id"],
        "experiment": record["experiment"],
        "display_label": record["display_label"],
        "arm_id": record["arm_id"],
        "batch": record["batch"],
        "status": record["status"],
        "model": record["model"],
        "endpoint": record["endpoint"],
        "task_set": record["task_set"],
        "task_count": record["task_count"],
        "seed": record["seed"],
        "generations": record["generations"],
        "population": record["population"],
        "comparison_group": record["comparison_group"],
        "analysis_only": record["analysis_only"],
        "artifact_path": record["artifact_path"],
        "timestamp": record["timestamp"],
        "calls": record["calls"],
        "fitness": record["fitness"],
        "fitness_sources": record["fitness_sources"],
        "status_note": note_for(record["experiment"]),
    }


def _sort_key(experiment: str, artifact_id: str) -> tuple:
    """E0..E15 first (numeric order), then replications grouped with E8."""
    order = {
        "E0": 0,
        "E1": 1,
        "E2": 2,
        "E4": 4,
        "E5": 5,
        "E6": 6,
        "E7": 7,
        "E8": 8,
        "E8_FOLLOWUP": 8,
        "E8_FOLLOWUP2": 8,
        "E9": 9,
        "E10": 10,
        "E11": 11,
        "E12": 12,
        "E13": 13,
        "E14": 14,
        "E15": 15,
    }
    return (order.get(experiment, 99), experiment, artifact_id)
