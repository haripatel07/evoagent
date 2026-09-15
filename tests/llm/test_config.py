from evoagent.llm.config import LLMSettings


def test_default_settings_point_to_local_provider():
    settings = LLMSettings()

    assert settings.base_url == "http://localhost:11434/v1"
    assert settings.api_key is None
    assert settings.timeout_seconds == 60.0
    assert settings.default_max_tokens == 512


def test_from_env_reads_custom_values():
    env = {
        "EVOAGENT_LLM_BASE_URL": "http://localhost:9999/v1",
        "EVOAGENT_API_KEY": "test-key",
        "EVOAGENT_LLM_TIMEOUT": "30.0",
        "EVOAGENT_LLM_MAX_TOKENS": "256",
    }

    settings = LLMSettings.from_env(env)

    assert settings.base_url == "http://localhost:9999/v1"
    assert settings.api_key == "test-key"
    assert settings.timeout_seconds == 30.0
    assert settings.default_max_tokens == 256


def test_from_env_reads_openai_key():
    settings = LLMSettings.from_env(
        {"OPENAI_API_KEY": "openai-key"}
    )

    assert settings.api_key == "openai-key"


def test_from_env_without_key_returns_none():
    settings = LLMSettings.from_env({})

    assert settings.api_key is None


def test_invalid_timeout_is_rejected():
    try:
        LLMSettings(timeout_seconds=0)
        assert False
    except Exception:
        pass
