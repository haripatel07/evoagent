#!/usr/bin/env python3
"""
Create the IFEval 3-way split manifest for ConfigRouter.

Splits the 541 IFEval tasks into:
- search: 150 tasks (candidate configuration search)
- dev: 250 tasks (router training, best-fixed baseline selection)
- test: 141 tasks (frozen evaluation)

Uses deterministic seed 42 for reproducibility.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from evoagent.benchmarks.loader import load_benchmark


def main() -> None:
    repo_root = Path(__file__).resolve().parents[1]
    tasks = load_benchmark(repo_root / "benchmarks" / "ifeval_train.yaml")
    # Also include ifeval_test.yaml tasks to get all 541
    test_tasks = load_benchmark(repo_root / "benchmarks" / "ifeval_test.yaml")
    all_tasks = tasks + test_tasks

    print(f"Total IFEval tasks: {len(all_tasks)}")
    assert len(all_tasks) == 541, f"Expected 541 tasks, got {len(all_tasks)}"

    # Deterministic shuffle with seed 42
    import random
    rng = random.Random(42)
    shuffled = list(all_tasks)
    rng.shuffle(shuffled)

    # Split: search=150, dev=250, test=141
    search_tasks = shuffled[:150]
    dev_tasks = shuffled[150:400]
    test_tasks = shuffled[400:]

    # Verify no overlap
    search_ids = {t.id for t in search_tasks}
    dev_ids = {t.id for t in dev_tasks}
    test_ids = {t.id for t in test_tasks}
    assert search_ids.isdisjoint(dev_ids)
    assert search_ids.isdisjoint(test_ids)
    assert dev_ids.isdisjoint(test_ids)
    assert len(search_ids) == 150
    assert len(dev_ids) == 250
    assert len(test_ids) == 141

    # Build manifest
    manifest = {
        "seed": 42,
        "total_tasks": 541,
        "source": "data/raw/ifeval.jsonl",
        "label": "internal_holdout",
        "partitions": {
            "search": {"ids": [t.id for t in search_tasks], "n": 150},
            "dev": {"ids": [t.id for t in dev_tasks], "n": 250},
            "test": {"ids": [t.id for t in test_tasks], "n": 141},
        },
        "created_at": "2026-10-18T00:00:00",  # placeholder
        "hash": "",
    }

    # Compute hash of question IDs for integrity
    all_ids = (
        [t.id for t in search_tasks]
        + [t.id for t in dev_tasks]
        + [t.id for t in test_tasks]
    )
    manifest["hash"] = hashlib.sha256("|".join(sorted(all_ids)).encode()).hexdigest()[:16]

    # Add timestamp
    from datetime import datetime, timezone
    manifest["created_at"] = datetime.now(timezone.utc).isoformat()

    # Save
    out_dir = repo_root / "results" / "router"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "split.json"

    with out_path.open("w") as f:
        json.dump(manifest, f, indent=2)

    print(f"Split manifest saved to {out_path}")
    print(f"  search: {manifest['partitions']['search']['n']}")
    print(f"  dev:    {manifest['partitions']['dev']['n']}")
    print(f"  test:   {manifest['partitions']['test']['n']}")
    print(f"  hash:   {manifest['hash']}")


if __name__ == "__main__":
    main()