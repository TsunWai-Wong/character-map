"""Tests for the character photo service, with fake sources."""

import datetime as dt
from typing import Any, cast

from src.adapters.mediawiki import MediaWikiAdapter
from src.adapters.tvmaze import TvmazeAdapter
from src.core.errors import ProviderError
from src.core.schema import Photo
from src.services.characters import CharacterService
from tests.fakes import make_settings

_FETCHED_AT = dt.datetime(2026, 12, 1, tzinfo=dt.UTC)


def _make_photo(source: str, name: str) -> Photo:
    """Return a photo of a named page.

    Args:
        source: The site.
        name: The page's name.

    Returns:
        The photo.
    """
    return Photo(
        source=source,
        url=f"https://{source}.test/{name}",
        fetched_at=_FETCHED_AT,
        name=name,
        image_url=f"https://img.test/{name}.jpg",
    )


class _FakeFandom:
    """Stands in for MediaWikiAdapter. Serves set character photos."""

    def __init__(
        self,
        pages: dict[str, str],
        searches: dict[str, list[str]],
        error: ProviderError | None = None,
    ) -> None:
        """Set up the fake.

        Args:
            pages: The character page each exact title leads to.
            searches: The page names each search finds, best first.
            error: Raised by every call, if given.
        """
        self.source = "fandom"
        self.pages = pages
        self.searches = searches
        self.error = error
        self.calls: list[tuple[str, str]] = []

    def fetch_photo(self, wiki: str, title: str, categories: list[str]) -> Photo | None:
        """Record the lookup and return the page's photo.

        Args:
            wiki: The wiki's name.
            title: The title.
            categories: The character category words.

        Returns:
            The photo, or None.
        """
        self.calls.append((wiki, title))
        if self.error:
            raise self.error
        page = self.pages.get(title)
        return _make_photo(self.source, page) if page else None

    def search_photos(
        self, wiki: str, query: str, limit: int, categories: list[str]
    ) -> list[Photo]:
        """Record the search and return its set hits.

        Args:
            wiki: The wiki's name.
            query: The search text.
            limit: The most hits.
            categories: The character category words.

        Returns:
            The photos.
        """
        self.calls.append((wiki, f"search:{query}"))
        names = self.searches.get(query, [])[:limit]
        return [_make_photo(self.source, name) for name in names]


class _FakeTvmaze:
    """Stands in for TvmazeAdapter. Serves a set cast."""

    def __init__(self, names: list[str], error: ProviderError | None = None) -> None:
        """Set up the fake.

        Args:
            names: The cast's character names.
            error: Raised by every call, if given.
        """
        self.source = "tvmaze"
        self.names = names
        self.error = error
        self.calls: list[str] = []

    def fetch_cast_photos(self, show: str) -> list[Photo]:
        """Record the call and return the cast's photos.

        Args:
            show: The show's name.

        Returns:
            The photos.
        """
        self.calls.append(show)
        if self.error:
            raise self.error
        return [_make_photo(self.source, name) for name in self.names]


def _make_service(
    fandom: _FakeFandom, tvmaze: _FakeTvmaze, **settings: Any
) -> CharacterService:
    """Return a service over the fakes.

    Args:
        fandom: The fake Fandom.
        tvmaze: The fake TVmaze.
        settings: Settings fields to replace.

    Returns:
        The service.
    """
    return CharacterService(
        cast(MediaWikiAdapter, fandom),
        cast(TvmazeAdapter, tvmaze),
        make_settings(**settings),
    )


def test_fandom_exact_page_first() -> None:
    """The exact page is trusted, even when it redirects to another name."""
    fandom = _FakeFandom({"Saul Goodman": "Jimmy McGill"}, {})
    tvmaze = _FakeTvmaze(["Saul Goodman"])
    result = _make_service(fandom, tvmaze).find_photos(
        "Breaking Bad", "series", ["Saul Goodman"]
    )
    [photo] = result.items
    assert photo.character == "Saul Goodman"
    assert photo.name == "Jimmy McGill"
    assert photo.image_url == "https://img.test/Jimmy McGill.jpg"
    assert photo.source == "fandom"
    assert fandom.calls == [("breakingbad", "Saul Goodman")]
    assert tvmaze.calls == []


def test_search_hit_must_match_name() -> None:
    """A search hit counts only if it matches the name. Exact names win."""
    searches = {
        "Walt": ["Walter White"],
        "Walter White": ["Walter White Jr.", "Walter White"],
        "Nobody": ["Skyler White"],
    }
    fandom = _FakeFandom({}, searches)
    result = _make_service(fandom, _FakeTvmaze([])).find_photos(
        "Breaking Bad", "movie", ["Walt", "Walter White", "Nobody"]
    )
    assert [(p.character, p.name) for p in result.items] == [
        ("Walt", "Walter White"),
        ("Walter White", "Walter White"),
    ]
    assert result.warnings == ["No photo found for: Nobody."]


def test_tvmaze_fallback_for_series() -> None:
    """Names Fandom lacks come from the TVmaze cast, fetched once."""
    fandom = _FakeFandom({"Walter White": "Walter White"}, {})
    tvmaze = _FakeTvmaze(["Jesse Pinkman", "Saul Goodman"])
    result = _make_service(fandom, tvmaze).find_photos(
        "Breaking Bad", "series", ["Walter White", "Saul", "Jesse Pinkman"]
    )
    assert [(p.character, p.source) for p in result.items] == [
        ("Walter White", "fandom"),
        ("Saul", "tvmaze"),
        ("Jesse Pinkman", "tvmaze"),
    ]
    assert tvmaze.calls == ["Breaking Bad"]
    assert result.sources_used == ["fandom", "tvmaze"]


def test_movie_skips_tvmaze() -> None:
    """TVmaze only lists TV shows, so a movie never asks it."""
    tvmaze = _FakeTvmaze(["Dom Cobb"])
    result = _make_service(_FakeFandom({}, {}), tvmaze).find_photos(
        "Inception", "movie", ["Dom Cobb"]
    )
    assert result.items == []
    assert tvmaze.calls == []


def test_failed_wiki_is_asked_once() -> None:
    """After Fandom fails, later names go straight to TVmaze."""
    fandom = _FakeFandom({}, {}, ProviderError("fandom", "not found"))
    tvmaze = _FakeTvmaze(["Walter White", "Jesse Pinkman"])
    result = _make_service(fandom, tvmaze).find_photos(
        "Breaking Bad", "series", ["Walter White", "Jesse Pinkman"], "bb"
    )
    assert len(result.items) == 2
    assert fandom.calls == [("bb", "Walter White")]
    assert result.warnings == ["fandom failed: not found"]


def test_every_source_failed() -> None:
    """When every call fails, the result is an error."""
    fandom = _FakeFandom({}, {}, ProviderError("fandom", "not found"))
    result = _make_service(fandom, _FakeTvmaze([])).find_photos(
        "Inception", "movie", ["Dom Cobb"]
    )
    assert result.error == "fandom failed: not found"


def test_names_are_cleaned_and_limited() -> None:
    """Blank and repeated names go, and names past the limit are dropped."""
    fandom = _FakeFandom({"A": "A", "B": "B"}, {})
    result = _make_service(fandom, _FakeTvmaze([]), photo_characters_max=1).find_photos(
        "Show", "series", [" A ", "", "A", "B"]
    )
    assert [p.character for p in result.items] == ["A"]
    assert result.warnings == ["Only the first 1 characters were used."]


def test_rejects_bad_input() -> None:
    """An unknown kind or no names is an error, with no calls."""
    fandom = _FakeFandom({}, {})
    service = _make_service(fandom, _FakeTvmaze([]))
    assert service.find_photos("Show", "book", ["A"]).error is not None
    assert service.find_photos("Show", "series", [" "]).error == (
        "Give at least one character name."
    )
    assert fandom.calls == []
