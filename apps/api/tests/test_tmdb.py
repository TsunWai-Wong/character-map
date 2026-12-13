"""Tests for the TMDB adapter. No network."""

import datetime as dt
from collections.abc import Mapping
from typing import cast

import pytest

from src.adapters.tmdb import TmdbAdapter
from src.core.cache import Fetched
from src.core.errors import ProviderError
from src.core.http import HttpClient, ParamValue
from src.core.schema import JsonObject

_FETCHED_AT = dt.datetime(2026, 12, 1, tzinfo=dt.UTC)
_CAST = [
    {"character": "Kim Ki-taek", "profile_path": "/song.jpg"},
    {"character": "Pizza Man", "profile_path": None},
]


class _FakeHttp:
    """Stands in for HttpClient. Records calls and returns a set reply per URL."""

    def __init__(self, movies: list[JsonObject], credits: JsonObject) -> None:
        """Set up the fake.

        Args:
            movies: The movies that a search finds.
            credits: The reply about a movie's cast.
        """
        self.source = "tmdb"
        self.movies = movies
        self.credits = credits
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
        is_search = url.endswith("/search/movie")
        return Fetched(
            {"results": self.movies} if is_search else self.credits, _FETCHED_AT
        )


def _make_adapter(fake: _FakeHttp) -> TmdbAdapter:
    """Return an adapter over the fake client."""
    return TmdbAdapter(
        cast(HttpClient, fake), "https://tmdb.test/3", "https://img.test/w500", 16
    )


def test_fetch_cast_photos() -> None:
    """The best match's actors with a photo are read, by character."""
    movies = [{"id": 7, "genre_ids": [35]}, {"id": 8, "genre_ids": []}]
    fake = _FakeHttp(movies, {"cast": _CAST})

    photos = _make_adapter(fake).fetch_cast_photos("Parasite")

    assert [(p.name, p.image_url) for p in photos] == [
        ("Kim Ki-taek", "https://img.test/w500/song.jpg")
    ]
    assert fake.calls == [
        ("https://tmdb.test/3/search/movie", {"query": "Parasite"}),
        ("https://tmdb.test/3/movie/7/credits", {}),
    ]


@pytest.mark.parametrize("movies", [[], [{"id": 7, "genre_ids": [16]}]])
def test_unknown_and_animated_movies_have_no_photos(movies: list[JsonObject]) -> None:
    """The cast is not even asked for."""
    fake = _FakeHttp(movies, {"cast": _CAST})
    assert _make_adapter(fake).fetch_cast_photos("Toy Story") == []
    assert len(fake.calls) == 1


def test_malformed_reply() -> None:
    """A movie without a cast becomes a ProviderError."""
    fake = _FakeHttp([{"id": 7, "genre_ids": []}], {})
    with pytest.raises(ProviderError, match="unexpected response"):
        _make_adapter(fake).fetch_cast_photos("Parasite")
