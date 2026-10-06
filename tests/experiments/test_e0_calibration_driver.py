"""E0 calibration driver safety tests — offline only (no provider, no network).

``scripts/run_e0_calibration.py`` was the one live driver that shipped
without an authorization gate and without an overwrite guard, so a stray
invocation could rewrite the protected ``results/final/e0_calibration/``
artifacts before any provider check ran. These tests pin the fix: the
§9 gate ships closed, the exact confirmation string is required, the
existing ``result.json`` is refused before anything is written, and a
test harness can never reach provider execution.

No test writes any file under ``results/``; the protected E0 artifacts
stay byte-identical.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

from evoagent.experiments.b3_batch import PROTECTED_ARTIFACTS

ROOT = Path(__file__).resolve().parents[2]
E0_DIR = ROOT / "results" / "final" / "e0_calibration"


def _load_driver():
    path = ROOT / "scripts" / "run_e0_calibration.py"
    spec = importlib.util.spec_from_file_location("run_e0_calibration_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _digests() -> dict[str, str]:
    return {
        path.name: hashlib.md5(path.read_bytes()).hexdigest()
        for path in sorted(E0_DIR.glob("*.json"))
    }


def test_gate_ships_closed_and_confirmation_cleared():
    module = _load_driver()

    assert module.E0_AUTHORIZATION_GRANTED is False
    assert module.E0_USER_CONFIRMATION_RECEIVED == ""


def test_driver_confirmation_matches_the_recorded_e0_receipt():
    module = _load_driver()
    receipt = json.loads((E0_DIR / "result.json").read_text(encoding="utf-8"))

    authorization = receipt["metadata"]["authorization"]
    assert authorization["granted"] is True
    assert module.CONFIRMATION == authorization["confirmation_string"]


def test_main_returns_open_gate_message_without_touching_evidence(capsys):
    module = _load_driver()
    before = _digests()

    assert module.main() == 1

    assert "NOT EXECUTED" in capsys.readouterr().out
    assert _digests() == before


def test_main_rejects_a_confirmation_that_was_not_received():
    module = _load_driver()
    module.E0_AUTHORIZATION_GRANTED = True
    module.E0_USER_CONFIRMATION_RECEIVED = ""
    before = _digests()

    with pytest.raises(SystemExit, match="confirmation mismatch"):
        module.main()

    assert _digests() == before


def test_main_refuses_to_overwrite_the_existing_protected_result(capsys):
    module = _load_driver()
    module.E0_AUTHORIZATION_GRANTED = True
    module.E0_USER_CONFIRMATION_RECEIVED = module.CONFIRMATION
    before = _digests()

    assert module.main() == 2

    assert "refusing to overwrite" in capsys.readouterr().out
    assert _digests() == before


def test_e0_artifacts_still_match_the_pinned_md5s():
    e0_pinned = {
        relative: expected
        for relative, expected in PROTECTED_ARTIFACTS.items()
        if "e0_calibration" in relative
    }

    assert len(e0_pinned) == 3
    for relative, expected in e0_pinned.items():
        actual = hashlib.md5((ROOT / relative).read_bytes()).hexdigest()
        assert actual == expected, f"{relative} changed: {actual} != {expected}"
