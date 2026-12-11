"""Errors raised by the adapters."""

from collections.abc import Iterator
from contextlib import contextmanager


class ProviderError(Exception):
    """An API call failed. The message is safe to show the model."""

    def __init__(self, source: str, reason: str) -> None:
        """Build the error.

        Args:
            source: The API that failed, such as "wikipedia".
            reason: A short reason. Must never contain a URL or a key.
        """
        super().__init__(f"{source} failed: {reason}")
        self.source = source
        self.reason = reason


@contextmanager
def guard_parsing(source: str) -> Iterator[None]:
    """Turn a malformed API response into a ProviderError.

    Args:
        source: The API whose response is being read.

    Yields:
        Nothing.

    Raises:
        ProviderError: The response did not have the expected shape.
    """
    try:
        yield
    except (AttributeError, IndexError, KeyError, TypeError, ValueError) as exc:
        raise ProviderError(source, "unexpected response") from exc
