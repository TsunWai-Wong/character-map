"""Load and validate settings from .env and config.toml."""

from pathlib import Path
from typing import Annotated, Literal

from pydantic import (
    NonNegativeFloat,
    NonNegativeInt,
    PositiveFloat,
    PositiveInt,
    StringConstraints,
)
from pydantic_settings import (
    BaseSettings,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
    TomlConfigSettingsSource,
)

NonBlankStr = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
MediaKind = Literal["movie", "series"]


class Settings(BaseSettings):
    """All application settings, typed and validated."""

    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parent.parent / ".env",
        toml_file=Path(__file__).resolve().parent.parent / "config.toml",
        env_ignore_empty=True,
        extra="ignore",
        frozen=True,
    )

    # From .env
    app_user_agent: NonBlankStr
    wikipedia_api_url: NonBlankStr
    fandom_api_url: NonBlankStr
    tvmaze_base_url: NonBlankStr

    # From config.toml
    http_timeout_s: PositiveFloat
    http_retries: NonNegativeInt
    http_backoff_s: NonNegativeFloat
    http_max_retry_wait_s: NonNegativeFloat
    cache_dir: Path
    cache_ttl_wikipedia_s: NonNegativeInt
    cache_ttl_fandom_s: NonNegativeInt
    cache_ttl_tvmaze_s: NonNegativeInt
    rate_interval_wikipedia_s: NonNegativeFloat
    rate_interval_fandom_s: NonNegativeFloat
    rate_interval_tvmaze_s: NonNegativeFloat
    wikipedia_language: NonBlankStr
    wikipedia_search_filters: dict[MediaKind, NonBlankStr]
    plot_section_names: list[NonBlankStr]
    episode_section_names: list[NonBlankStr]
    season_heading_words: list[NonBlankStr]
    plot_text_max_chars: PositiveInt
    plot_seasons_max: PositiveInt
    plot_episodes_max: PositiveInt
    fandom_search_limit: PositiveInt
    fandom_character_categories: list[NonBlankStr]
    photo_characters_max: PositiveInt

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        """Add config.toml as the lowest-priority source.

        Args:
            settings_cls: The settings class being loaded.
            init_settings: Values passed to the constructor.
            env_settings: Values from the process environment.
            dotenv_settings: Values from .env.
            file_secret_settings: Values from secret files, which are unused.

        Returns:
            The sources to read, highest priority first.
        """
        return (
            init_settings,
            env_settings,
            dotenv_settings,
            TomlConfigSettingsSource(settings_cls),
        )
