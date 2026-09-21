"""Stage 1 — Read-only result loader (safe, bounded, validated)."""
import json, pathlib
from typing import Optional, Dict, Any

class ResultLoader:
    DEFAULT_DIR = "results"
    MAX_FILE_BYTES = 500_000

    def __init__(self, results_dir: str = DEFAULT_DIR):
        self.dir = pathlib.Path(results_dir).resolve()
        if not self.dir.exists() or not self.dir.is_dir():
            raise ValueError("Invalid results directory")

    def load(self, filename: str) -> Dict[str, Any]:
        # Prevent traversal / absolute paths
        if filename.startswith("/") or ".." in filename.split("/") or "\\" in filename:
            raise ValueError("Invalid filename: traversal or absolute path")
        target = (self.dir / filename).resolve()
        # Must stay inside results dir
        if not str(target).startswith(str(self.dir)):
            raise ValueError("Filename escapes results directory")
        if not target.exists() or not target.is_file():
            raise FileNotFoundError(f"Result file not found: {filename}")
        sz = target.stat().st_size
        if sz > self.MAX_FILE_BYTES:
            raise ValueError(f"File too large: {filename} ({sz} bytes)")
        try:
            with open(target, "r", encoding="utf-8") as f:
                return json.load(f)
        except json.JSONDecodeError as e:
            raise ValueError(f"Malformed JSON: {filename}: {e}")

    def list_available(self) -> list:
        files = sorted([f.name for f in self.dir.iterdir() if f.is_file() and f.name.endswith(".json")])
        return files
