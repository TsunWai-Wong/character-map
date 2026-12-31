"""Tests for the MediaWiki adapter. No network."""

import datetime as dt
from collections.abc import Mapping
from typing import cast

import pytest

from src.adapters.mediawiki import MediaWikiAdapter
from src.core.cache import Fetched
from src.core.errors import ProviderError
from src.core.http import HttpClient, ParamValue
from src.core.schema import JsonObject

_FETCHED_AT = dt.datetime(2026, 12, 1, tzinfo=dt.UTC)
_API_URL = "https://{wiki}.wiki.test/api.php"


class _FakeHttp:
    """Stands in for HttpClient. Records calls and returns a set reply."""

    def __init__(self, data: JsonObject) -> None:
        """Set up the fake.

        Args:
            data: The JSON that get_json returns.
        """
        self.source = "fandom"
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


def _make_adapter(fake: _FakeHttp) -> MediaWikiAdapter:
    """Return an adapter that calls the fake.

    Args:
        fake: The fake client.

    Returns:
        The adapter.
    """
    return MediaWikiAdapter(cast(HttpClient, fake), _API_URL, photo_size_px=500)


def _make_page(title: str, index: int = 1) -> JsonObject:
    """Return one page as the API sends it, with text, image and category.

    Args:
        title: The page title.
        index: The page's search rank.

    Returns:
        The page.
    """
    return {
        "title": title,
        "index": index,
        "fullurl": f"https://wiki.test/wiki/{title}",
        "revisions": [{"slots": {"main": {"content": f"Text of {title}."}}}],
        "thumbnail": {"source": f"https://img.test/{title}.jpg"},
        "categories": [{"title": "Category:Main Characters"}],
    }


def test_search_page_reads_fields() -> None:
    """The top hit's title, URL and text are read, from the named wiki."""
    fake = _FakeHttp({"query": {"pages": [_make_page("Walter White")]}})
    page = _make_adapter(fake).search_page("breakingbad", "Walt")
    assert page is not None
    assert page.source == "fandom"
    assert page.title == "Walter White"
    assert page.url == "https://wiki.test/wiki/Walter White"
    assert page.wikitext == "Text of Walter White."
    assert page.fetched_at == _FETCHED_AT
    [(url, params)] = fake.calls
    assert url == "https://breakingbad.wiki.test/api.php"
    assert params["generator"] == "search"
    assert params["gsrsearch"] == "Walt"
    assert params["gsrlimit"] == 1


def test_search_page_without_hits() -> None:
    """A reply with no "query" key means no match."""
    fake = _FakeHttp({"batchcomplete": True})
    assert _make_adapter(fake).search_page("en", "Nothing") is None


@pytest.mark.parametrize(
    ("title", "hits", "picked"),
    [
        ("Dark", {"Dark Shadows": 100, "Dark (TV series)": 90}, "Dark (TV series)"),
        (
            "drive",
            {"Drive (2019 film)": 17, "Drive (2011 film)": 97},
            "Drive (2011 film)",
        ),
        ("Dark (TV series)", {"Dark (TV series)": 9, "Dark": 10}, "Dark (TV series)"),
        ("Se7en", {"Seven (1995 film)": 90, "Se7en Up": 100}, "Seven (1995 film)"),
    ],
)
def test_find_article_prefers_the_exact_title(
    title: str, hits: dict[str, int], picked: str
) -> None:
    """The longest exact match wins. Without one, the top hit does.

    Args:
        title: The asked title.
        hits: Each hit's size, by title, best first.
        picked: The title that is read.
    """
    search = [{"title": name, "size": size} for name, size in hits.items()]
    fake = _FakeHttp({"query": {"search": search, "pages": [_make_page(picked)]}})
    page = _make_adapter(fake).find_article("en", title, "filter", 100)
    assert page is not None and page.title == picked
    [(_, searched), (_, fetched)] = fake.calls
    assert searched["srsearch"] == f"{title} filter"
    assert searched["srlimit"] == 100
    assert fetched["titles"] == picked


def test_find_article_without_hits() -> None:
    """No hit means no page, and no second call."""
    fake = _FakeHttp({"query": {"search": []}})
    assert _make_adapter(fake).find_article("en", "Nothing", "filter", 100) is None
    assert len(fake.calls) == 1


def test_fetch_page_follows_redirects() -> None:
    """A title lookup asks the API to follow redirects."""
    fake = _FakeHttp({"query": {"pages": [_make_page("Breaking Bad season 1")]}})
    page = _make_adapter(fake).fetch_page("en", "Breaking Bad (season 1)")
    assert page is not None and page.title == "Breaking Bad season 1"
    [(_, params)] = fake.calls
    assert params["titles"] == "Breaking Bad (season 1)"
    assert params["redirects"] == 1


def test_fetch_page_missing() -> None:
    """A missing page returns None."""
    fake = _FakeHttp({"query": {"pages": [{"title": "Nope", "missing": True}]}})
    assert _make_adapter(fake).fetch_page("en", "Nope") is None


def test_fetch_photos_reads_all_titles_at_once() -> None:
    """Photos come back by the asked title, through renames and redirects."""
    reply = {
        "normalized": [{"from": "saul", "to": "Saul"}],
        "redirects": [{"from": "Saul", "to": "Jimmy McGill"}],
        "pages": [
            _make_page("Jimmy McGill"),
            # An exact page counts without a character category.
            {**_make_page("Neo"), "categories": [{"title": "Category:Deceased"}]},
            {**_make_page("Cobb"), "categories": [{"title": "Disambiguations"}]},
            {"title": "Nope", "missing": True},
        ],
    }
    fake = _FakeHttp({"query": reply})
    photos = _make_adapter(fake).fetch_photos(
        "wiki", ["saul", "Neo", "Cobb", "Nope"], ["disambig"]
    )
    assert {title: photo.name for title, photo in photos.items()} == {
        "saul": "Jimmy McGill",
        "Neo": "Neo",
    }
    [(_, params)] = fake.calls
    assert params["titles"] == "saul|Neo|Cobb|Nope"
    assert params["redirects"] == 1


def test_search_photos_filters_and_sorts() -> None:
    """Pages come back by rank. Ones without an image or category are skipped."""
    house = {**_make_page("Saul's House", 1), "categories": [{"title": "Houses"}]}
    no_image = {**_make_page("Saul (Pilot)", 2)}
    del no_image["thumbnail"]
    pages = [_make_page("Saul Goodman Jr.", 4), _make_page("Jimmy McGill", 3)]
    fake = _FakeHttp({"query": {"pages": [house, no_image, *pages]}})
    photos = _make_adapter(fake).search_photos("bb", "Saul", 5, ["CHARACTER"])
    assert [photo.name for photo in photos] == ["Jimmy McGill", "Saul Goodman Jr."]
    [(_, params)] = fake.calls
    assert params["gsrlimit"] == 5


def test_invalid_wiki_name() -> None:
    """A name that could change the host is refused before any call."""
    fake = _FakeHttp({})
    with pytest.raises(ProviderError, match="invalid wiki name"):
        _make_adapter(fake).search_page("evil.test/x#", "Walt")
    assert fake.calls == []


def test_malformed_reply() -> None:
    """A reply of the wrong shape becomes a ProviderError."""
    fake = _FakeHttp({"query": {"pages": [{"title": "X", "revisions": []}]}})
    with pytest.raises(ProviderError, match="unexpected response"):
        _make_adapter(fake).fetch_page("en", "X")
