"""Tests for the TVmaze adapter. No network."""

import datetime as dt
from collections.abc import Mapping
from typing import cast

import pytest

from src.adapters.tvmaze import TvmazeAdapter
from src.core.cache import Fetched
from src.core.errors import ProviderError
from src.core.http import HttpClient, ParamValue
from src.core.schema import JsonObject

_FETCHED_AT = dt.datetime(2026, 12, 1, tzinfo=dt.UTC)


class _FakeHttp:
    """Stands in for HttpClient. Records calls and returns a set reply."""

    def __init__(self, data: JsonObject) -> None:
        """Set up the fake.

        Args:
            data: The JSON that get_json returns.
        """
        self.source = "tvmaze"
        self.data = data
        self.calls: list[tuple[str, dict[str, ParamValue]]] = []

    def get_json(self, url: str, params: Mapping[str, ParamValue]) -> Fetched:
        """Record the call and return the set JSON.

        Args:
            url: The URL.
            params: The query params.

        Returns:
            The set JSON.
        """
        self.calls.append((url, dict(params)))
        return Fetched(self.data, _FETCHED_AT)


def _make_member(name: str, image: JsonObject | None) -> JsonObject:
    """Return one cast entry as the API sends it.

    Args:
        name: The character's name.
        image: The character's image sizes, if any.

    Returns:
        The entry.
    """
    return {
        "person": {"name": "Actor"},
        "character": {"name": name, "url": f"https://tv.test/{name}", "image": image},
    }


def test_fetch_cast_photos() -> None:
    """Characters with an image are read, in billing order."""
    cast_list = [
        _make_member("Walter White", {"original": "https://img.test/w.jpg"}),
        _make_member("Extra", None),
        _make_member("Jesse Pinkman", {"medium": "https://img.test/j-m.jpg"}),
    ]
    fake = _FakeHttp({"name": "Breaking Bad", "_embedded": {"cast": cast_list}})
    adapter = TvmazeAdapter(cast(HttpClient, fake), "https://tvmaze.test/")
    photos = adapter.fetch_cast_photos("Breaking Bad")
    assert [(p.name, p.image_url) for p in photos] == [
        ("Walter White", "https://img.test/w.jpg"),
        ("Jesse Pinkman", "https://img.test/j-m.jpg"),
    ]
    assert photos[0].source == "tvmaze"
    assert photos[0].url == "https://tv.test/Walter White"
    assert fake.calls == [
        (
            "https://tvmaze.test/singlesearch/shows",
            {"q": "Breaking Bad", "embed": "cast"},
        )
    ]


def test_malformed_reply() -> None:
    """A show without embedded cast becomes a ProviderError."""
    fake = _FakeHttp({"name": "Breaking Bad"})
    adapter = TvmazeAdapter(cast(HttpClient, fake), "https://tvmaze.test")
    with pytest.raises(ProviderError, match="unexpected response"):
        adapter.fetch_cast_photos("Breaking Bad")
