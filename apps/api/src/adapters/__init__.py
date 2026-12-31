"""One adapter per API. Each returns the common schema."""

from dataclasses import dataclass

from pydantic import SecretStr

from src.adapters.mediawiki import MediaWikiAdapter
from src.adapters.tmdb import TmdbAdapter
from src.adapters.tvmaze import TvmazeAdapter
from src.config import Settings
from src.core.cache import DiskCache
from src.core.http import HttpClient
from src.core.rate_limit import RateLimiter


@dataclass(frozen=True)
class Adapters:
    """Every adapter the services can call."""

    wikipedia: MediaWikiAdapter
    fandom: MediaWikiAdapter
    tvmaze: TvmazeAdapter
    # None without an access token.
    tmdb: TmdbAdapter | None


def _build_client(
    settings: Settings,
    cache: DiskCache,
    source: str,
    error_field: str | None = None,
    token: SecretStr | None = None,
) -> HttpClient:
    """Build one API's client, reading its TTL and rate limit by name.

    Args:
        settings: The application settings.
        cache: The shared disk cache.
        source: The API's name. Must match its cache_ttl and rate_interval keys.
        error_field: A body field that marks an error sent with HTTP 200.
        token: The API's access token, if it needs one.

    Returns:
        The client.
    """
    headers = {"User-Agent": settings.app_user_agent}
    if token:
        headers["Authorization"] = f"Bearer {token.get_secret_value()}"
    return HttpClient(
        source=source,
        timeout_s=settings.http_timeout_s,
        retries=settings.http_retries,
        backoff_s=settings.http_backoff_s,
        max_retry_wait_s=settings.http_max_retry_wait_s,
        limiter=RateLimiter(getattr(settings, f"rate_interval_{source}_s")),
        cache=cache,
        ttl_s=getattr(settings, f"cache_ttl_{source}_s"),
        headers=headers,
        error_field=error_field,
        retry_codes=settings.http_retry_codes,
    )


def build_adapters(settings: Settings) -> Adapters:
    """Build every adapter from the settings.

    Args:
        settings: The application settings.

    Returns:
        All the adapters.
    """
    cache = DiskCache(settings.cache_dir)
    return Adapters(
        wikipedia=MediaWikiAdapter(
            _build_client(settings, cache, "wikipedia", error_field="error"),
            settings.wikipedia_api_url,
            settings.photo_size_px,
        ),
        fandom=MediaWikiAdapter(
            _build_client(settings, cache, "fandom", error_field="error"),
            settings.fandom_api_url,
            settings.photo_size_px,
        ),
        tvmaze=TvmazeAdapter(
            _build_client(settings, cache, "tvmaze"), settings.tvmaze_base_url
        ),
        tmdb=TmdbAdapter(
            _build_client(settings, cache, "tmdb", token=settings.tmdb_access_token),
            settings.tmdb_api_url,
            settings.tmdb_image_url,
            settings.tmdb_animation_genre,
        )
        if settings.tmdb_access_token
        else None,
    )
