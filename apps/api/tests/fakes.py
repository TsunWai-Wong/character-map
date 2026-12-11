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
        **overrides,
    )
