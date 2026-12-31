"""Load and validate settings from .env and config.toml."""

from enum import StrEnum
from pathlib import Path
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    NonNegativeFloat,
    NonNegativeInt,
    PositiveFloat,
    PositiveInt,
    SecretStr,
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
Probability = Annotated[float, Field(ge=0, le=1)]
Fraction = Annotated[float, Field(gt=0, le=1)]
ReasoningEffort = Literal["minimal", "low", "medium", "high"]


class DeciderApi(StrEnum):
    """How the decider's endpoint is addressed and its response wrapped."""

    SYSTEMONE = "systemone"
    CLOUDFLARE = "cloudflare"


class ToolRule(BaseModel):
    """A regex over "<tool name> <JSON arguments>", and why it matches."""

    model_config = ConfigDict(frozen=True)

    pattern: NonBlankStr
    reason: NonBlankStr


class TokenFactors(BaseModel):
    """Tokens for each character of a script, and for each numbered line."""

    model_config = ConfigDict(frozen=True)

    latin: PositiveFloat
    dense: PositiveFloat
    other: PositiveFloat
    line: PositiveFloat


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
    tmdb_api_url: NonBlankStr
    tmdb_image_url: NonBlankStr
    # TMDB is off without it.
    tmdb_access_token: SecretStr | None = None

    # From .env: models. A chain entry is a dict of ModelChoice fields.
    llm_provider: NonBlankStr
    llm_model: str | None = None
    llm_chain: list[dict[str, str | int | float | None]] | None = None
    gemini_api_key: SecretStr | None = None
    gemini_model: NonBlankStr
    openai_api_key: SecretStr | None = None
    openai_base_url: str | None = None
    openai_model: str | None = None
    openai_reasoning_effort: ReasoningEffort | None = None

    # From .env: the decider. Input checks are off without decider_url.
    decider_url: str | None = None
    decider_api_key: SecretStr | None = None
    decider_api: DeciderApi
    decider_gateway_id: str | None = None
    evaluator_model: str | None = None

    # From .env: services
    phoenix_collector_endpoint: NonBlankStr
    sandbox_proxy_url: NonBlankStr
    sandbox_image: NonBlankStr

    # From .env: the web app origins that may call the API from a browser
    cors_origins: list[str]

    # From .env: the built web app, if the API serves it too. The Mac app sets it.
    web_dir: Path | None = None

    # From .env: the cookie that gives each browser its user id
    cookie_secret: SecretStr
    cookie_secure: bool

    # From config.toml
    http_timeout_s: PositiveFloat
    http_retries: NonNegativeInt
    http_backoff_s: NonNegativeFloat
    http_max_retry_wait_s: NonNegativeFloat
    http_retry_codes: list[NonBlankStr]
    cache_dir: Path
    cache_ttl_wikipedia_s: NonNegativeInt
    cache_ttl_fandom_s: NonNegativeInt
    cache_ttl_tvmaze_s: NonNegativeInt
    cache_ttl_tmdb_s: NonNegativeInt
    rate_interval_wikipedia_s: NonNegativeFloat
    rate_interval_fandom_s: NonNegativeFloat
    rate_interval_tvmaze_s: NonNegativeFloat
    rate_interval_tmdb_s: NonNegativeFloat
    wikipedia_language: NonBlankStr
    wikipedia_search_filters: dict[MediaKind, NonBlankStr]
    wikipedia_search_limit: PositiveInt
    wikipedia_animation_category: NonBlankStr
    tmdb_animation_genre: PositiveInt
    plot_section_names: list[NonBlankStr]
    cast_section_names: list[NonBlankStr]
    episode_section_names: list[NonBlankStr]
    season_heading_words: list[NonBlankStr]
    plot_text_max_chars: PositiveInt
    cast_text_max_chars: PositiveInt
    plot_seasons_max: PositiveInt
    plot_episodes_max: PositiveInt
    fandom_search_limit: PositiveInt
    fandom_character_categories: list[NonBlankStr]
    fandom_skip_categories: list[NonBlankStr]
    photo_characters_max: PositiveInt
    photo_size_px: PositiveInt

    # From config.toml: agent and models
    agent_max_steps: PositiveInt
    prompts_dir: Path
    gemini_thinking_level: ReasoningEffort
    llm_max_attempts: PositiveInt
    llm_timeout_seconds: PositiveFloat
    llm_token_budget: PositiveInt
    llm_backoff_seconds: NonNegativeFloat
    llm_unavailable_rest_seconds: NonNegativeFloat
    llm_exhausted_rest_seconds: NonNegativeFloat
    evaluator_timeout_seconds: PositiveFloat
    evaluator_max_attempts: PositiveInt
    evaluator_backoff_seconds: NonNegativeFloat

    # From config.toml: the ChatGPT login
    chatgpt_app_name: NonBlankStr
    chatgpt_issuer: NonBlankStr
    chatgpt_authorize_url: NonBlankStr
    chatgpt_token_url: NonBlankStr
    chatgpt_revoke_url: NonBlankStr
    chatgpt_keys_url: NonBlankStr
    chatgpt_resource: NonBlankStr
    chatgpt_scopes: list[NonBlankStr]
    chatgpt_login_file: Path
    chatgpt_login_timeout_seconds: PositiveFloat
    chatgpt_refresh_margin_seconds: PositiveFloat

    # From config.toml: chat titles
    chat_title_max_chars: PositiveInt
    chat_title_timeout_seconds: PositiveFloat

    # From config.toml: users and model use
    cookie_max_age_seconds: PositiveInt
    session_idle_minutes: PositiveInt
    daily_model_calls_per_user: PositiveInt
    daily_model_calls_per_ip: PositiveInt
    daily_model_calls_total: PositiveInt
    daily_upload_bytes_per_user: PositiveInt
    daily_upload_bytes_per_ip: PositiveInt
    daily_upload_bytes_total: PositiveInt

    # From config.toml: documents the user attaches
    documents_dir: Path
    cleanup_interval_seconds: PositiveFloat
    document_types: list[NonBlankStr]
    document_max_bytes: PositiveInt
    document_max_tokens: PositiveInt
    document_chunk_tokens: PositiveInt
    document_chunk_interval_seconds: NonNegativeFloat
    document_token_factors: TokenFactors
    document_estimate_low: PositiveFloat
    document_estimate_high: PositiveFloat
    document_encodings: list[NonBlankStr]
    document_paragraph_max_chars: PositiveInt
    # At least 2, to show the first and the last match.
    document_search_hits_max: Annotated[int, Field(ge=2)]
    document_search_context_chars: PositiveInt
    document_summary_max_words: PositiveInt
    document_reader_max_steps: PositiveInt
    epub_max_unzipped_bytes: PositiveInt
    pdf_min_chars_per_page: PositiveInt
    pdf_margin_lines: PositiveInt
    pdf_margin_min_share: Fraction

    # From config.toml: guardrails
    guard_injection_threshold: Probability
    guard_off_topic_threshold: Probability
    guard_context_max_chars: PositiveInt
    grounding_result_max_chars: PositiveInt
    grounding_enforce: bool
    grounding_max_rounds: NonNegativeInt
    review_agent_name: NonBlankStr
    review_max_rounds: PositiveInt
    review_fail_open: bool
    tool_output_max_chars: PositiveInt
    tool_blocked_rules: list[ToolRule]
    tool_approval_rules: list[ToolRule]
    step_budget_max: PositiveInt
    step_budget_min: NonNegativeInt

    # From config.toml: context and sub-agents
    context_skills_max_chars: PositiveInt
    context_skill_docs_max_chars: PositiveInt
    context_keep_last_runs: NonNegativeInt
    context_compress_threshold: Fraction
    subagent_max_workers: PositiveInt
    subagent_max_steps: PositiveInt
    subagent_max_depth: NonNegativeInt
    subagent_join_timeout_seconds: PositiveFloat

    # From config.toml: skills and the sandbox
    skills_dir: Path
    skill_doc_max_chars: PositiveInt
    skill_output_dir: Path
    user_env_dir: Path
    skill_script_commands: dict[str, list[NonBlankStr]]
    skill_script_base_env: list[NonBlankStr]
    skill_script_env: dict[str, list[NonBlankStr]]
    skill_script_network: list[NonBlankStr]
    skill_script_output_max_chars: PositiveInt
    skill_script_timeout_seconds: PositiveFloat
    sandbox_max_runs: PositiveInt
    sandbox_script_commands: dict[str, list[NonBlankStr]]
    sandbox_network_prefix: NonBlankStr
    sandbox_run_dir: Path
    sandbox_uid_base: PositiveInt
    sandbox_tmpfs_size: NonBlankStr
    sandbox_memory_limit: NonBlankStr
    sandbox_cpus: NonBlankStr
    sandbox_pids_limit: PositiveInt

    # From config.toml: tracing
    tracing_probe_timeout_s: PositiveFloat
    tracing_project_name: NonBlankStr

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
