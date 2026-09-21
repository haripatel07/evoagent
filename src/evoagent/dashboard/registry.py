"""Stage 1 — Experiment registry (read-only discovery, deterministic)."""
from .result_loader import ResultLoader

class ExperimentRegistry:
    def __init__(self, loader: ResultLoader = None):
        self.loader = loader or ResultLoader()

    def discover(self) -> list[dict]:
        names = self.loader.list_available()
        experiments = []
        for name in names:
            try:
                data = self.loader.load(name)
                meta = {
                    "id": name.replace(".json", ""),
                    "filename": name,
                    "status": "available" if isinstance(data, dict) else "invalid",
                    "keys": list(data.keys())[:5] if isinstance(data, dict) else [],
                }
                if name.startswith("phase8_"):
                    meta["label"] = "phase8_infrastructure"
                    meta["status"] = "incomplete_real_llm_required"
                if name == "review1_result.json":
                    meta["label"] = "review1_frozen"
                if name == "diagnostic_result.json":
                    meta["label"] = "phase8a_diagnostic"
                experiments.append(meta)
            except Exception as e:
                experiments.append({
                    "id": name.replace(".json", ""),
                    "filename": name,
                    "status": "error",
                    "error": str(e),
                })
        experiments.sort(key=lambda x: x["id"])
        return experiments
