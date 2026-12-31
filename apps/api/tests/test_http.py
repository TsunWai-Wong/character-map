"""Tests for the shared HTTP client, with a mock transport."""

from collections.abc import Callable
from pathlib import Path

import httpx
import pytest

from src.core.cache import DiskCache
from src.core.errors import ProviderError
from src.core.http import HttpClient
from src.core.rate_limit import RateLimiter


def _make_client(
    tmp_path: Path,
    reply: Callable[[httpx.Request], httpx.Response],
    ttl_s: int,
    retries: int = 0,
) -> tuple[HttpClient, list[httpx.Request]]:
    """Return a client whose requests go to a handler, and the requests seen.

    Args:
        tmp_path: The cache folder.
        reply: Answers each request.
        ttl_s: How long responses stay cached.
        retries: How many times to retry.

    Returns:
        The client and the list it records requests in.
    """
    seen: list[httpx.Request] = []

    def handle(request: httpx.Request) -> httpx.Response:
        """Record the request and answer it."""
        seen.append(request)
        return reply(request)

    client = HttpClient(
        source="wiki",
        timeout_s=1.0,
        retries=retries,
        backoff_s=0.0,
        max_retry_wait_s=0.0,
        limiter=RateLimiter(0.0),
        cache=DiskCache(tmp_path),
        ttl_s=ttl_s,
        error_field="error",
        retry_codes=["busy"],
    )
    client._client = httpx.Client(transport=httpx.MockTransport(handle))
    return client, seen


def test_not_found(tmp_path: Path) -> None:
    """A 404 reads as "not found", without the URL."""
    client, _ = _make_client(tmp_path, lambda _: httpx.Response(404), ttl_s=0)
    with pytest.raises(ProviderError, match="^wiki failed: not found$"):
        client.get_json("https://missing.wiki.test/api.php", {})


def test_error_field(tmp_path: Path) -> None:
    """An error sent with HTTP 200 raises, naming its code."""
    body = {"error": {"code": "badvalue", "info": "Bad."}}
    client, _ = _make_client(tmp_path, lambda _: httpx.Response(200, json=body), 0)
    with pytest.raises(ProviderError, match="API error: badvalue"):
        client.get_json("https://wiki.test/api.php", {"action": "query"})


def test_retry_code(tmp_path: Path) -> None:
    """A listed code is retried, up to the limit. Other codes are not."""
    busy = httpx.Response(200, json={"error": {"code": "busy"}})
    bad = httpx.Response(200, json={"error": {"code": "badvalue"}})
    replies = [busy, httpx.Response(200, json={"ok": 1}), busy, busy, bad]
    client, seen = _make_client(tmp_path, lambda _: replies[len(seen) - 1], 0, 1)
    assert client.get_json("https://wiki.test/api.php", {}).data == {"ok": 1}
    with pytest.raises(ProviderError, match="API error: busy"):
        client.get_json("https://wiki.test/api.php", {})
    with pytest.raises(ProviderError, match="API error: badvalue"):
        client.get_json("https://wiki.test/api.php", {})
    assert len(seen) == 5


def test_caches_replies(tmp_path: Path) -> None:
    """A second call with the same query is served from the cache."""
    reply = httpx.Response(200, json={"ok": 1})
    client, seen = _make_client(tmp_path, lambda _: reply, ttl_s=60)
    first = client.get_json("https://wiki.test/api.php", {"q": "a", "x": None})
    second = client.get_json("https://wiki.test/api.php", {"q": "a"})
    assert first.data == second.data == {"ok": 1}
    assert len(seen) == 1
    assert seen[0].url.params.get("x") is None
