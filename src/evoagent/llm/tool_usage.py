"""
Tool-usage architectural reporting (A11).

The verified current architecture has no tool genes, no tools array, and
no tool-call executor behavior. Tool-usage effects are therefore NOT
EVALUABLE. This module records that fact honestly for reports.

Never interpret tool_calls=0 as evidence that tools are ineffective.
"""

TOOL_USAGE_STATUS = "not_evaluable_agent_architecture_has_no_tools"
TOOL_USAGE_DOCUMENTATION = (
    "Tool-usage effects are not measurable in this system."
)


def tool_usage_metadata() -> dict:
    """
    Return the honest tool-usage metadata block.

    tool_calls is recorded as 0 only as an architectural constant (no tool
    layer exists), never as an empirical measurement.
    """
    return {
        "status": TOOL_USAGE_STATUS,
        "tool_calls": 0,
        "tool_calls_note": (
            "Architectural constant: no tool layer exists in the genome, "
            "prompts, or executor. This 0 is NOT evidence that tools are "
            "ineffective."
        ),
        "documentation": TOOL_USAGE_DOCUMENTATION,
    }
