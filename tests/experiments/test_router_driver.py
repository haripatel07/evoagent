"""ConfigRouter gated driver tests — offline only (no provider, no network).

Verifies the split manifest, the authorization gate, the exact confirmation
string (single line, on file in ``docs/authorization.md``), and that the driver
refuses to run without proper authorization.

Status recorded: **ROUTER AUTHORIZED / RUNNING** (authorized in-session
2026-10-18). The gate ships closed in the committed tree and a session opens it
by exporting ``ROUTER_AUTHORIZATION_GRANTED=1``; the refusal behaviour is still
guarded by re-closing the gate with monkeypatch.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
DRIVER_PATH = ROOT / "scripts" / "run_router_experiment.py"


def _load_driver():
    spec = importlib.util.spec_from_file_location("run_router_experiment_test", DRIVER_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_gate_ships_closed_in_the_committed_tree() -> None:
    module = _load_driver()
    assert module.ROUTER_AUTHORIZATION_GRANTED is False


def test_gate_opens_with_environment_variable(monkeypatch) -> None:
    monkeypatch.setenv("ROUTER_AUTHORIZATION_GRANTED", "1")
    module = _load_driver()
    assert module.ROUTER_AUTHORIZATION_GRANTED is True


def test_confirmation_is_single_line() -> None:
    module = _load_driver()
    assert "\n" not in module.ROUTER_CONFIRMATION
    assert module.ROUTER_CONFIRMATION.strip() == module.ROUTER_CONFIRMATION


@pytest.mark.parametrize(
    "required",
    [
        "ConfigRouter",
        "search 150",
        "dev 250",
        "test 141",
        "4 configs",
        "qwen2.5:1.5b",
        "512 tokens",
        "temp 0.3",
        "depth-3 tree",
        "min-leaf 12",
        "internal holdout split",
        "No test-set tuning",
    ],
)
def test_confirmation_names_every_frozen_parameter(required: str) -> None:
    module = _load_driver()
    assert required in module.ROUTER_CONFIRMATION


def test_confirmation_string_is_on_file_in_authorization_doc() -> None:
    module = _load_driver()
    docs = (ROOT / "docs" / "authorization.md").read_text(encoding="utf-8")
    assert module.ROUTER_CONFIRMATION in docs


def test_driver_refuses_when_gate_is_closed(monkeypatch) -> None:
    module = _load_driver()
    monkeypatch.setattr(module, "ROUTER_AUTHORIZATION_GRANTED", False)
    args = argparse.Namespace(authorize=module.ROUTER_CONFIRMATION)
    with pytest.raises(SystemExit) as exc:
        module._check_authorization(args)
    assert exc.value.code == 1


def test_driver_rejects_wrong_confirmation(monkeypatch) -> None:
    module = _load_driver()
    monkeypatch.setattr(module, "ROUTER_AUTHORIZATION_GRANTED", True)
    args = argparse.Namespace(authorize="definitely not the string")
    with pytest.raises(SystemExit) as exc:
        module._check_authorization(args)
    assert exc.value.code == 1


def test_driver_accepts_exact_confirmation_when_open(monkeypatch) -> None:
    module = _load_driver()
    monkeypatch.setattr(module, "ROUTER_AUTHORIZATION_GRANTED", True)
    args = argparse.Namespace(authorize=module.ROUTER_CONFIRMATION)
    # Should not raise.
    module._check_authorization(args)


def test_split_manifest_is_valid() -> None:
    import json

    path = ROOT / "results" / "router" / "split.json"
    assert path.exists(), "run scripts/create_ifeval_split.py first"
    manifest = json.loads(path.read_text(encoding="utf-8"))

    assert manifest["seed"] == 42
    assert manifest["total_tasks"] == 541
    assert manifest["label"] == "internal_holdout"

    parts = manifest["partitions"]
    assert parts["search"]["n"] == 150
    assert parts["dev"]["n"] == 250
    assert parts["test"]["n"] == 141

    search = set(parts["search"]["ids"])
    dev = set(parts["dev"]["ids"])
    test = set(parts["test"]["ids"])
    assert len(search) == 150
    assert len(dev) == 250
    assert len(test) == 141
    assert search.isdisjoint(dev)
    assert search.isdisjoint(test)
    assert dev.isdisjoint(test)
    assert len(search | dev | test) == 541


def test_split_manifest_hash_matches_ids() -> None:
    import json

    path = ROOT / "results" / "router" / "split.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    parts = manifest["partitions"]
    all_ids = (
        parts["search"]["ids"] + parts["dev"]["ids"] + parts["test"]["ids"]
    )
    expected = hashlib.sha256("|".join(sorted(all_ids)).encode()).hexdigest()[:16]
    assert manifest["hash"] == expected


def test_split_ids_exist_in_benchmark_loader() -> None:
    import json

    from evoagent.benchmarks.loader import load_benchmark

    tasks = load_benchmark(str(ROOT / "benchmarks" / "ifeval_train.yaml"))
    tasks += load_benchmark(str(ROOT / "benchmarks" / "ifeval_test.yaml"))
    all_ids = {t.id for t in tasks}

    manifest = json.loads(
        (ROOT / "results" / "router" / "split.json").read_text(encoding="utf-8")
    )
    for partition in manifest["partitions"].values():
        assert set(partition["ids"]).issubset(all_ids)
