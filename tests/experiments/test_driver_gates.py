"""Driver authorization-gate policy tests — offline only (no provider, no network).

The repository states that every real-LLM driver ships with its
authorization gate set to ``False`` and refuses to run without a fresh
in-session confirmation string. That claim used to be false: three
drivers (E1 recovery, E2, E4) were left with open gates after their
authorized 2026-09-27 executions, and the E0/E1-fresh drivers had no
gate at all.

These tests make the claim executable: every ``scripts/run_*.py`` gate
is closed, every in-session confirmation slot is empty, and every driver
that can spend provider calls declares a gate by name. Nothing here
imports a driver's ``main()`` and nothing writes a file.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "scripts"

# Every driver that can issue a provider call, with the gate it declares.
# run_e12.py is analysis-only (0 provider calls) and declares none.
LIVE_DRIVER_GATES = {
    "run_e0_calibration.py": "E0_AUTHORIZATION_GRANTED",
    "run_e1_research.py": "E1_FRESH_AUTHORIZATION_GRANTED",
    "run_e1_recovery.py": "RECOVERY_AUTHORIZATION_GRANTED",
    "run_e2_static.py": "B2_AUTHORIZATION_GRANTED",
    "run_e4_random_search.py": "B2_AUTHORIZATION_GRANTED",
    "run_b3_arm.py": "B3A_AUTHORIZATION_GRANTED",
    "run_e11_pop6_recovery.py": "E11_RECOVERY_AUTHORIZATION_GRANTED",
    "run_e8_arm.py": "E8_AUTHORIZATION_GRANTED",
    "run_e8_followup.py": "E8_FOLLOWUP_AUTHORIZATION_GRANTED",
    "run_e8_followup2.py": "E8_FOLLOWUP2_AUTHORIZATION_GRANTED",
    "run_e13.py": "E13_AUTHORIZATION_GRANTED",
    "run_e14.py": "E14_AUTHORIZATION_GRANTED",
    "run_e15.py": "E15_AUTHORIZATION_GRANTED",
    "run_e16.py": "E16_AUTHORIZATION_GRANTED",
}


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name[:-3], SCRIPTS / name)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _gates(module) -> dict[str, object]:
    return {
        attribute: getattr(module, attribute)
        for attribute in dir(module)
        if attribute.endswith("_AUTHORIZATION_GRANTED")
    }


def _session_slots(module) -> dict[str, object]:
    return {
        attribute: getattr(module, attribute)
        for attribute in dir(module)
        if attribute.endswith("_SESSION_CONFIRMATION_RECEIVED")
    }


def _slots(module) -> dict[str, object]:
    """Every in-source confirmation slot, evidence receipts included."""
    return {
        attribute: getattr(module, attribute)
        for attribute in dir(module)
        if attribute.endswith("SESSION_CONFIRMATION_RECEIVED")
        or attribute.endswith("USER_CONFIRMATION_RECEIVED")
    }


# Receipts that are executed-sheet evidence and are deliberately kept
# populated. Each one is paired with an empty *_SESSION_CONFIRMATION_RECEIVED
# slot, which is what a re-run has to type.
EVIDENCE_RECEIPTS = {
    "USER_CONFIRMATION_RECEIVED",  # E2
    "USER_RESUME_CONFIRMATION_RECEIVED",  # E4 attempt 2
}


def test_every_run_driver_ships_with_closed_gates():
    paths = sorted(SCRIPTS.glob("run_*.py"))
    assert len(paths) >= 13

    for path in paths:
        module = _load(path.name)
        for attribute, value in _gates(module).items():
            assert value is False, (
                f"{path.name}:{attribute} ships open ({value!r}); every gate "
                "must be False in the committed tree"
            )
        for attribute, value in _session_slots(module).items():
            assert value == "", (
                f"{path.name}:{attribute} is not empty; in-session "
                "confirmation slots ship empty"
            )


def test_every_live_driver_declares_a_closed_gate():
    for name, gate in LIVE_DRIVER_GATES.items():
        module = _load(name)
        gates = _gates(module)

        assert gate in gates, f"{name} does not declare {gate}"
        assert gates[gate] is False, f"{name}:{gate} ships open"


def test_live_driver_names_exist_and_offline_scripts_are_excluded():
    for name in LIVE_DRIVER_GATES:
        assert (SCRIPTS / name).is_file(), f"missing driver scripts/{name}"

    # Analysis-only and preparation scripts make no provider calls.
    assert (SCRIPTS / "run_e12.py").is_file()
    assert _gates(_load("run_e12.py")) == {}


def test_every_live_driver_requires_a_fresh_typed_string():
    """A closed gate alone is not enough: re-execution must need typing.

    Every live driver either ships an empty confirmation slot (the string
    has to be typed into it) or keeps an executed-sheet evidence receipt
    plus a separate empty in-session slot that a re-run has to type.
    """

    for name in LIVE_DRIVER_GATES:
        module = _load(name)
        slots = _slots(module)

        assert slots, f"{name} declares no confirmation slot at all"
        session = {
            attribute: value
            for attribute, value in slots.items()
            if attribute.endswith("_SESSION_CONFIRMATION_RECEIVED")
        }

        for attribute, value in slots.items():
            if attribute in EVIDENCE_RECEIPTS:
                assert value, (
                    f"{name}:{attribute} lost its executed-sheet evidence "
                    "receipt; it must stay populated"
                )
                assert session, (
                    f"{name} keeps {attribute} but declares no "
                    "*_SESSION_CONFIRMATION_RECEIVED slot to type into"
                )
            else:
                assert value == "", (
                    f"{name}:{attribute} ships a pre-filled confirmation "
                    "slot; only the gate and the empty slot may ship"
                )
