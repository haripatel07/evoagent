import os

from pydantic import BaseModel, Field


class LLMExecutionConfig(BaseModel):
    """
    Execution-level guardrails for real LLM runs.

    Controls how many calls are allowed, how transient failures are retried,
    whether successful responses are cached, and any per-run timeout
    override. These settings keep LLM-backed evolution safe and observably
    bounded without coupling it to a specific provider.
    """

    max_calls: int | None = Field(
        default=None,
        ge=1,
        description="Maximum provider calls per run; None means unlimited.",
    )
    max_retries: int = Field(
        default=0,
        ge=0,
        description="Retry attempts after a transient failure.",
    )
    retry_delay_seconds: float = Field(
        default=0.0,
        ge=0.0,
        description="Delay between retry attempts.",
    )
    use_cache: bool = Field(
        default=False,
        description="Serve identical calls from cache when enabled.",
    )
    cache_path: str | None = Field(
        default=None,
        description="Optional JSON file for cache persistence.",
    )
    timeout_seconds: float | None = Field(
        default=None,
        gt=0.0,
        description="Per-run timeout override; None keeps LLMSettings default.",
    )


class LLMSettings(BaseModel):
    """
    Provider-level settings for real LLM execution.

    These settings configure how an LLM endpoint is reached. They are
    intentionally separated from AgentConfig so agent logic does not depend
    on a specific provider.
    """

    base_url: str = Field(
        default="http://localhost:11434/v1",
        min_length=1,
    )
    api_key: str | None = None
    timeout_seconds: float = Field(default=60.0, gt=0.0)
    default_max_tokens: int = Field(default=512, ge=1)

    @classmethod
    def from_env(cls, environment: dict | None = None) -> "LLMSettings":
        """
        Build settings from environment variables.

        The default base URL targets a local OpenAI-compatible endpoint such
        as Ollama, keeping the framework usable without a paid provider.

        Supported variables:
            EVOAGENT_LLM_BASE_URL
            EVOAGENT_API_KEY
            EVOAGENT_LLM_API_KEY
            OPENAI_API_KEY
            EVOAGENT_LLM_TIMEOUT
            EVOAGENT_LLM_MAX_TOKENS
        """
        env = os.environ if environment is None else environment

        return cls(
            base_url=env.get(
                "EVOAGENT_LLM_BASE_URL",
                "http://localhost:11434/v1",
            ),
            api_key=(
                env.get("EVOAGENT_API_KEY")
                or env.get("EVOAGENT_LLM_API_KEY")
                or env.get("OPENAI_API_KEY")
            ),
            timeout_seconds=float(
                env.get("EVOAGENT_LLM_TIMEOUT", 60.0)
            ),
            default_max_tokens=int(
                env.get("EVOAGENT_LLM_MAX_TOKENS", 512)
            ),
        )
