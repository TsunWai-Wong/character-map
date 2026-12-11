"""One adapter per API. Each returns the common schema."""

from collections.abc import Mapping
from dataclasses import dataclass

from src.adapters.mediawiki import MediaWikiAdapter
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


def _build_client(
    settings: Settings,
    cache: DiskCache,
    source: str,
    error_field: str | None = None,
) -> HttpClient:
    """Build one API's client, reading its TTL and rate limit by name.

    Args:
        settings: The application settings.
        cache: The shared disk cache.
        source: The API's name. Must match its cache_ttl and rate_interval keys.
        error_field: A body field that marks an error sent with HTTP 200.

    Returns:
        The client.
    """
    headers: Mapping[str, str] = {"User-Agent": settings.app_user_agent}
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
        ),
        fandom=MediaWikiAdapter(
            _build_client(settings, cache, "fandom", error_field="error"),
            settings.fandom_api_url,
        ),
        tvmaze=TvmazeAdapter(
            _build_client(settings, cache, "tvmaze"), settings.tvmaze_base_url
        ),
    )
