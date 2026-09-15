import os

from pydantic import BaseModel, Field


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
