"""
Token usage capture from OpenAI-compatible responses (A9).

Captures prompt/completion/total tokens when the provider returns a
`usage` field. Never estimates tokens. When usage is absent,
tokens.available=false with an exact unavailable reason.
"""

from pydantic import BaseModel, Field


class TokenUsage(BaseModel):
    """
    Honest token accounting for one or more provider calls.
    """

    available: bool = Field(
        default=False,
        description=(
            "True only when the provider response included a usage object."
        ),
    )
    prompt_tokens: int | None = Field(default=None, ge=0)
    completion_tokens: int | None = Field(default=None, ge=0)
    total_tokens: int | None = Field(default=None, ge=0)
    unavailable_reason: str | None = Field(
        default=None,
        description=(
            "Exact reason tokens are unavailable (e.g. "
            "'provider_response_missing_usage')."
        ),
    )


UNAVAILABLE_MISSING_USAGE = "provider_response_missing_usage"
UNAVAILABLE_NO_CALLS = "no_provider_calls_recorded"


def extract_usage(response_data: dict | None) -> TokenUsage:
    """
    Extract token usage from an OpenAI-compatible response payload.

    If `usage` is missing or lacks required integer fields, returns
    available=False with an exact reason. Never fabricates values.
    """
    if not response_data or not isinstance(response_data, dict):
        return TokenUsage(
            available=False,
            unavailable_reason=UNAVAILABLE_MISSING_USAGE,
        )

    usage = response_data.get("usage")
    if not isinstance(usage, dict):
        return TokenUsage(
            available=False,
            unavailable_reason=UNAVAILABLE_MISSING_USAGE,
        )

    prompt = usage.get("prompt_tokens")
    completion = usage.get("completion_tokens")
    total = usage.get("total_tokens")

    if not all(
        isinstance(v, int) and v >= 0
        for v in (prompt, completion, total)
    ):
        return TokenUsage(
            available=False,
            unavailable_reason=UNAVAILABLE_MISSING_USAGE,
        )

    return TokenUsage(
        available=True,
        prompt_tokens=prompt,
        completion_tokens=completion,
        total_tokens=total,
        unavailable_reason=None,
    )


def aggregate_token_usage(usages: list[TokenUsage]) -> TokenUsage:
    """
    Aggregate multiple per-call TokenUsage records.

    If any call had usage available, sums the available fields and reports
    available=True. If no call had usage, reports available=False with an
    exact reason.
    """
    if not usages:
        return TokenUsage(
            available=False,
            unavailable_reason=UNAVAILABLE_NO_CALLS,
        )

    available = [u for u in usages if u.available]
    if not available:
        return TokenUsage(
            available=False,
            unavailable_reason=UNAVAILABLE_MISSING_USAGE,
        )

    return TokenUsage(
        available=True,
        prompt_tokens=sum(u.prompt_tokens or 0 for u in available),
        completion_tokens=sum(u.completion_tokens or 0 for u in available),
        total_tokens=sum(u.total_tokens or 0 for u in available),
        unavailable_reason=None,
    )
