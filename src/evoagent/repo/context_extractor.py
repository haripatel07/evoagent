"""Bounded context extraction (Phase 10 Stage 1)."""
from .inspector import SafeRepoInspector
from .models import BoundedContext

class ContextExtractor:
    def __init__(self, inspector: SafeRepoInspector, max_chars=3000, max_files=20):
        self.inspector = inspector
        self.max_chars = max_chars
        self.max_files = max_files

    def extract(self, target_files=None) -> BoundedContext:
        inspection = self.inspector.inspect()
        files = inspection["files"]
        if target_files:
            files = [f for f in files if any(f.startswith(t.replace("/","\\")) or f == t for t in target_files)]
        # Bounded excerpts
        excerpts: dict[str, str] = {}
        warnings = list(inspection["warnings"])
        for f in files[:self.max_files]:
            try:
                fp = self.inspector.root / f
                content = fp.read_text(encoding="utf-8", errors="ignore")
                excerpts[f] = content[:self.max_chars] + ("... [truncated]" if len(content) > self.max_chars else "")
            except Exception as e:
                warnings.append(f"Read error: {f} — {e}")
        return BoundedContext(
            root=str(self.inspector.root),
            discovered_files=files,
            warnings=warnings,
            incomplete=len(files) >= self.inspector.include_max or bool(warnings),
            # Note: BoundedContext model does not have excerpts; kept separate above for simplicity
        )
