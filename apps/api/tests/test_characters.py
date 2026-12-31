"""Tests for the character photo service, with fake sources."""

import datetime as dt
from typing import Any, cast

import pytest

from src.adapters.mediawiki import MediaWikiAdapter
from src.adapters.tmdb import TmdbAdapter
from src.adapters.tvmaze import TvmazeAdapter
from src.core.errors import ProviderError
from src.core.schema import Photo, WikiPage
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
        self, wiki: str, pages: dict[str, str], searches: dict[str, list[str]]
    ) -> None:
        """Set up the fake.

        Args:
            wiki: The only wiki that exists.
            pages: The character page each exact title leads to.
            searches: The page names each search finds, best first.
        """
        self.source = "fandom"
        self.wiki = wiki
        self.pages = pages
        self.searches = searches
        self.calls: list[tuple[str, str]] = []

    def fetch_photos(
        self, wiki: str, titles: list[str], skip_categories: list[str]
    ) -> dict[str, Photo]:
        """Record the lookup and return the pages' photos.

        Args:
            wiki: The wiki's name.
            titles: The titles.
            skip_categories: The words for pages to skip.

        Returns:
            The photos, by title.
        """
        self.calls.append((wiki, "|".join(titles)))
        if wiki != self.wiki:
            raise ProviderError(self.source, "not found")
        return {
            title: _make_photo(self.source, self.pages[title])
            for title in titles
            if title in self.pages
        }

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


class _FakeWikipedia:
    """Stands in for MediaWikiAdapter. Serves one article and any actor's photo."""

    def __init__(self, wikitext: str = "") -> None:
        """Set up the fake.

        Args:
            wikitext: The article's source text.
        """
        self.source = "wikipedia"
        self.wikitext = wikitext
        self.calls: list[str] = []

    def find_article(
        self, wiki: str, title: str, search_filter: str, limit: int
    ) -> WikiPage:
        """Record the title and return the article.

        Args:
            wiki: The language.
            title: The title.
            search_filter: The filter.
            limit: The most hits.

        Returns:
            The article.
        """
        self.calls.append(title)
        return WikiPage(
            source=self.source,
            url="https://wikipedia.test/Article",
            fetched_at=_FETCHED_AT,
            title="Article",
            wikitext=self.wikitext,
        )

    def fetch_photos(
        self, wiki: str, titles: list[str], skip_categories: list[str]
    ) -> dict[str, Photo]:
        """Return a photo of each actor.

        Args:
            wiki: The language.
            titles: The actors.
            skip_categories: The words for pages to skip.

        Returns:
            The photos, by actor.
        """
        return {title: _make_photo(self.source, title) for title in titles}


class _FakeCast:
    """Stands in for TvmazeAdapter and TmdbAdapter. Serves a set cast."""

    def __init__(
        self, names: list[str], error: ProviderError | None = None, source: str = "tv"
    ) -> None:
        """Set up the fake.

        Args:
            names: The cast's character names.
            error: Raised by every call, if given.
            source: The API's name.
        """
        self.source = source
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
    fandom: _FakeFandom,
    tvmaze: _FakeCast,
    wikipedia: _FakeWikipedia | None = None,
    tmdb: _FakeCast | None = None,
    **settings: Any,
) -> CharacterService:
    """Return a service over the fakes.

    Args:
        fandom: The fake Fandom.
        tvmaze: The fake TVmaze.
        wikipedia: The fake Wikipedia. None has no cast lists.
        tmdb: The fake TMDB. None leaves it out.
        settings: Settings fields to replace.

    Returns:
        The service.
    """
    return CharacterService(
        cast(MediaWikiAdapter, wikipedia or _FakeWikipedia()),
        cast(MediaWikiAdapter, fandom),
        cast(TvmazeAdapter, tvmaze),
        cast(TmdbAdapter | None, tmdb),
        make_settings(**settings),
    )


def test_one_request_covers_the_cast() -> None:
    """Exact pages are trusted, even when they redirect to another name."""
    pages = {"Saul Goodman": "Jimmy McGill", "Walter White": "Walter White"}
    fandom = _FakeFandom("breakingbad", pages, {})
    tvmaze = _FakeCast([])
    photos = _make_service(fandom, tvmaze).find_photos(
        "Breaking Bad", "series", ["Saul Goodman", "Walter White"]
    )
    assert photos == {
        "Saul Goodman": "https://img.test/Jimmy McGill.jpg",
        "Walter White": "https://img.test/Walter White.jpg",
    }
    assert fandom.calls == [("breakingbad", "Saul Goodman|Walter White")]
    assert tvmaze.calls == []


def test_only_missing_names_are_searched() -> None:
    """A search hit counts only if it matches the name. Exact names win."""
    searches = {
        "Walt": ["Walter White"],
        "Jesse": ["Jesse Pinkman", "Jesse"],
        "Nobody": ["Skyler White"],
    }
    fandom = _FakeFandom("breakingbad", {"Hank": "Hank Schrader"}, searches)
    photos = _make_service(fandom, _FakeCast([])).find_photos(
        "Breaking Bad", "movie", ["Hank", "Walt", "Jesse", "Nobody"]
    )
    assert photos == {
        "Hank": "https://img.test/Hank Schrader.jpg",
        "Walt": "https://img.test/Walter White.jpg",
        "Jesse": "https://img.test/Jesse.jpg",
    }
    assert [call for _, call in fandom.calls[1:]] == [
        "search:Walt",
        "search:Jesse",
        "search:Nobody",
    ]


@pytest.mark.parametrize(
    ("title", "wiki", "known", "asked"),
    [
        ("The Office", "theoffice", None, ["theoffice"]),
        ("The Matrix", "matrix", None, ["thematrix", "matrix"]),
        ("The Matrix", "matrix", "matrix", ["matrix"]),
        ("Dark", "dark", "nope", ["nope", "dark"]),
        ("Dark", "other", None, ["dark"]),
    ],
)
def test_wikis_are_tried_in_turn(
    title: str, wiki: str, known: str | None, asked: list[str]
) -> None:
    """The known wiki goes first, then the title, then without its "The"."""
    fandom = _FakeFandom(wiki, {"Neo": "Neo"}, {})
    photos = _make_service(fandom, _FakeCast([])).find_photos(
        title, "movie", ["Neo"], known
    )
    assert [name for name, _ in fandom.calls] == asked
    assert list(photos) == (["Neo"] if asked[-1] == wiki else [])


def test_tvmaze_fills_gaps_for_series_only() -> None:
    """Names Fandom lacks in a series come from the TVmaze cast."""
    fandom = _FakeFandom("show", {"Walter White": "Walter White"}, {})
    tvmaze = _FakeCast(["Jesse Pinkman", "Saul Goodman"])
    service = _make_service(fandom, tvmaze)
    names = ["Walter White", "Saul", "Nobody"]

    assert list(service.find_photos("Show", "movie", names)) == ["Walter White"]
    assert tvmaze.calls == []
    assert list(service.find_photos("Show", "series", names)) == names[:2]
    assert tvmaze.calls == ["Show"]


_CAST_LIST = "== Cast ==\n* [[Song Kang-ho]] as Kim Ki-taek, the father\n"


def test_movie_gaps_are_filled_by_wikipedia_then_tmdb() -> None:
    """Each source is asked only for the names that the ones before it lack."""
    fandom = _FakeFandom("parasite", {"Min-hyuk": "Min-hyuk"}, {})
    wikipedia = _FakeWikipedia(_CAST_LIST)
    tmdb = _FakeCast(["Kim Ki-taek", "Moon-gwang"], source="tmdb")
    service = _make_service(fandom, _FakeCast([]), wikipedia, tmdb)

    assert service.find_photos("Parasite", "movie", ["Min-hyuk", "Ki-taek"]) == {
        "Min-hyuk": "https://img.test/Min-hyuk.jpg",
        "Ki-taek": "https://img.test/Song Kang-ho.jpg",
    }
    assert tmdb.calls == []
    assert service.find_photos("Parasite", "movie", ["Moon-gwang", "Nobody"]) == {
        "Moon-gwang": "https://img.test/Moon-gwang.jpg"
    }
    assert tmdb.calls == ["Parasite"]


def test_animated_movie_gets_no_voice_actors() -> None:
    """A voice actor's face is not the character's."""
    page = f"{_CAST_LIST}[[Category:2001 Japanese animated films]]"
    fandom = _FakeFandom("movie", {}, {})
    service = _make_service(fandom, _FakeCast([]), _FakeWikipedia(page))
    assert service.find_photos("Movie", "movie", ["Kim Ki-taek"]) == {}


def test_blank_names_get_no_photo() -> None:
    """A card without a name must not get the first photo of the cast."""
    service = _make_service(_FakeFandom("show", {}, {}), _FakeCast(["Jesse"]))
    assert service.find_photos("Show", "series", ["", "?"]) == {}


def test_names_past_the_limit_are_dropped() -> None:
    """One request takes only so many names."""
    fandom = _FakeFandom("show", {"A": "A", "B": "B"}, {})
    service = _make_service(fandom, _FakeCast([]), photo_characters_max=1)
    assert list(service.find_photos("Show", "movie", ["A", "B"])) == ["A"]
