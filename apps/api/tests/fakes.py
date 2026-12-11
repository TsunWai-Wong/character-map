"""Helpers shared by the service and tool tests."""

from typing import Any

from src.config import Settings


def make_settings(**overrides: Any) -> Settings:
    """Return the settings in config.toml, with test URLs and any overrides.

    Args:
        overrides: Settings fields to replace.

    Returns:
        The settings.
    """
    return Settings(
        app_user_agent="gen-ui-tests",
        wikipedia_api_url="https://{wiki}.wikipedia.test/api.php",
        fandom_api_url="https://{wiki}.fandom.test/api.php",
        tvmaze_base_url="https://tvmaze.test",
        llm_provider="gemini",
        gemini_model="gemini-test",
        decider_api="systemone",
        phoenix_collector_endpoint="http://phoenix.test",
        sandbox_proxy_url="http://sandbox-proxy.test:3128",
        sandbox_image="sandbox-test",
        cors_origins=["http://web.test"],
        **overrides,
    )
