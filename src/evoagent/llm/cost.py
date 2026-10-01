"""
Cost metadata conventions (A10).

Local Ollama: provider_monetary_cost is always
"not_applicable_local_ollama". local_execution_cost is "not_measured".
Wall-clock time is recorded separately. No dollar estimates, no cloud
pricing imports.
"""

PROVIDER_MONETARY_COST_LOCAL = "not_applicable_local_ollama"
LOCAL_EXECUTION_COST = "not_measured"


def cost_metadata(wall_clock_seconds: float | None = None) -> dict:
    """
    Return the honest cost metadata block for experiment reports.

    Args:
        wall_clock_seconds: Measured wall-clock duration of the run, if
            available. Never fabricated.
    """
    return {
        "provider_monetary_cost": PROVIDER_MONETARY_COST_LOCAL,
        "local_execution_cost": LOCAL_EXECUTION_COST,
        "wall_clock_seconds": wall_clock_seconds,
        "note": (
            "Local Ollama execution incurs no monetary provider cost. "
            "Wall-clock time is measured separately; no dollar estimates "
            "are produced."
        ),
    }
