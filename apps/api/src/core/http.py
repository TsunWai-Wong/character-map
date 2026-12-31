"""The HTTP client every adapter uses."""

import datetime as dt
import json
import logging
import time
from collections.abc import Mapping, Sequence

import httpx

from src.core.cache import DiskCache, Fetched
from src.core.errors import ProviderError
from src.core.rate_limit import RateLimiter
from src.core.schema import JsonObject, parse_int

ParamValue = str | int | None


class HttpClient:
    """Calls one API with a timeout, retries, rate limit and disk cache."""

    def __init__(
        self,
        source: str,
        timeout_s: float,
        retries: int,
        backoff_s: float,
        max_retry_wait_s: float,
        limiter: RateLimiter,
        cache: DiskCache,
        ttl_s: int,
        headers: Mapping[str, str] | None = None,
        error_field: str | None = None,
        retry_codes: Sequence[str] = (),
    ) -> None:
        """Set up the client.

        Args:
            source: The API's name, used in items, errors and the cache.
            timeout_s: The timeout of one attempt.
            retries: How many times to retry after the first attempt.
            backoff_s: The first wait between attempts. It doubles each time.
            max_retry_wait_s: The longest Retry-After to wait through. Past
                this, calls fail fast until the wait is over.
            limiter: Spaces out this API's requests.
            cache: Where responses are stored.
            ttl_s: How long responses stay fresh. 0 turns caching off.
            headers: Headers for every request.
            error_field: A body field that marks an error sent with HTTP 200.
            retry_codes: The codes in that field that are worth a retry.
        """
        self.source = source
        self._retries = retries
        self._backoff_s = backoff_s
        self._max_retry_wait_s = max_retry_wait_s
        self._error_field = error_field
        self._retry_codes = retry_codes
        self._paused_until = 0.0
        self._limiter = limiter
        self._cache = cache
        self._ttl_s = ttl_s
        self._client = httpx.Client(
            timeout=timeout_s, headers=dict(headers or {}), follow_redirects=True
        )
        # httpx logs full URLs at INFO.
        logging.getLogger("httpx").setLevel(logging.WARNING)

    def get_json(self, url: str, params: Mapping[str, ParamValue]) -> Fetched:
        """Fetch a JSON object, from the cache if it is fresh.

        Args:
            url: The full URL, without the query.
            params: Query values. None values are left out.

        Returns:
            The response and when it was fetched.

        Raises:
            ProviderError: The call failed after all retries.
        """
        query = {k: v for k, v in params.items() if v is not None}
        key = json.dumps([url, sorted(query.items())])

        if self._ttl_s:
            cached = self._cache.read_entry(self.source, key, self._ttl_s)
            if cached:
                return cached

        data = self._send_request(url, query)
        response = Fetched(data, dt.datetime.now(dt.UTC))
        if self._ttl_s:
            self._cache.write_entry(self.source, key, response)
        return response

    def _send_request(self, url: str, query: Mapping[str, str | int]) -> JsonObject:
        """Send a request, retrying on timeouts, 429, 5xx and the retry codes.

        Errors never quote httpx's message, because it can hold the URL.
        """
        reason = ""
        wait_s = 0.0
        for attempt in range(self._retries + 1):
            remaining = self._paused_until - time.monotonic()
            if remaining > 0:
                raise ProviderError(
                    self.source, f"rate limited, retry in {remaining:.0f}s"
                )
            if attempt:
                time.sleep(max(wait_s, self._backoff_s * 2 ** (attempt - 1)))
            self._limiter.wait_turn()
            try:
                response = self._client.get(url, params=query)
            except httpx.TimeoutException:
                reason = "timeout"
                continue
            except httpx.TransportError:
                reason = "network error"
                continue
            if response.status_code == 429 or response.status_code >= 500:
                reason = f"HTTP {response.status_code}"
                wait_s = parse_int(response.headers.get("Retry-After")) or 0.0
                if wait_s > self._max_retry_wait_s:
                    self._paused_until = time.monotonic() + wait_s
                continue
            if response.status_code == 404:
                raise ProviderError(self.source, "not found")
            if not response.is_success:
                raise ProviderError(self.source, f"HTTP {response.status_code}")
            data = self._read_object(response)
            if not self._error_field or self._error_field not in data:
                return data
            error = data[self._error_field]
            code = error.get("code") if isinstance(error, dict) else error
            reason = f"API error: {code}"
            if code not in self._retry_codes:
                raise ProviderError(self.source, reason)
        raise ProviderError(self.source, reason)

    def _read_object(self, response: httpx.Response) -> JsonObject:
        """Parse a response body that must be a JSON object."""
        try:
            data = response.json()
        except ValueError:
            raise ProviderError(self.source, "response was not JSON") from None
        if not isinstance(data, dict):
            raise ProviderError(self.source, "response was not a JSON object")
        return data
