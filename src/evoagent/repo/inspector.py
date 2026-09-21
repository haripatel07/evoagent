"""Safe bounded repository inspection (Phase 10 Stage 1)."""
import os, pathlib

class SafeRepoInspector:
    DEFAULT_EXCLUDES = {'.git', '.venv', '__pycache__', '.env', 'node_modules', '.pytest_cache'}
    DEFAULT_INCLUDE_MAX = 500
    DEFAULT_MAX_BYTES = 200_000

    def __init__(self, root: str, include_max=DEFAULT_INCLUDE_MAX, max_bytes=DEFAULT_MAX_BYTES, excludes=None):
        self.root = pathlib.Path(root).resolve()
        self.include_max = include_max
        self.max_bytes = max_bytes
        self.excludes = set(excludes or self.DEFAULT_EXCLUDES)
        self.warnings: list[str] = []

    def inspect(self) -> dict:
        if not self.root.exists() or not self.root.is_dir():
            raise ValueError("Invalid repository root")
        files = []
        for dirpath, dirnames, filenames in os.walk(str(self.root), followlinks=False):
            # Prevent traversal outside root
            pdir = pathlib.Path(dirpath).resolve()
            if not str(pdir).startswith(str(self.root)):
                continue
            # Exclude dirs
            dirnames[:] = [d for d in dirnames if d not in self.excludes and not d.startswith('.')]
            for f in filenames:
                if f in self.excludes or f.startswith('.'):
                    continue
                fp = pdir / f
                # Path traversal guard
                try:
                    fp_res = fp.resolve()
                    if not str(fp_res).startswith(str(self.root)):
                        continue
                except Exception:
                    continue
                # Skip symlinks to outside
                try:
                    if fp.is_symlink() and not str(fp.resolve()).startswith(str(self.root)):
                        continue
                except Exception:
                    pass
                # Size limit
                try:
                    sz = fp.stat().st_size
                    if sz > self.max_bytes:
                        self.warnings.append(f"File too large, skipped: {fp.name}")
                        continue
                except Exception:
                    self.warnings.append(f"Unreadable: {fp.name}")
                    continue
                files.append(str(fp.relative_to(self.root)))
                if len(files) >= self.include_max:
                    self.warnings.append("File count limit reached")
                    break
            if len(files) >= self.include_max:
                break
        files.sort()
        return {
            "root": str(self.root),
            "files": files,
            "file_count": len(files),
            "warnings": self.warnings,
        }
