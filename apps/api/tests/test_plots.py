"""Tests for the plot service, with fake wikis."""

import datetime as dt
from typing import Any, cast

from src.adapters.mediawiki import MediaWikiAdapter
from src.core.errors import ProviderError
from src.core.schema import EpisodePlot, Plot, WikiPage
from src.services.plots import PlotService
from tests.fakes import make_settings

_FETCHED_AT = dt.datetime(2026, 12, 1, tzinfo=dt.UTC)

_ARTICLE = """{{Infobox television
| name = Test Show
| list_episodes = List of Test Show episodes
}}
'''Test Show''' is a show.
== Premise ==
A teacher turns to [[crime]].<ref>{{cite web|url=x}}</ref>
== Production ==
Made in 2008.
"""

_LISTING = """== Series overview ==
{{Series overview}}
== Episodes ==
=== Season 1 (2008) ===
{{:Test Show season 1}}
=== Season 2 (2009) ===
{{Episode table |episodes =
{{Episode list
 |EpisodeNumber = 3
 |EpisodeNumber2 = 1
 |Title = [[Third (Test Show)|Third]]
 |ShortSummary = Third summary.
}}
{{Episode list
 |EpisodeNumber = 4
 |EpisodeNumber2 = 2
 |Title = Fourth
 |ShortSummary = Fourth summary.
}}
}}
=== Special (2010) ===
{{Episode list |EpisodeNumber = 5 |Title = Special |ShortSummary = Special.}}
== Other media ==
=== Season 1 (2011) ===
{{Episode list |EpisodeNumber = 1 |Title = Minisode |ShortSummary = Minisode.}}
"""

_SEASON_1 = """{{Episode list/sublist|Test Show season 1
 |EpisodeNumber = 1
 |EpisodeNumber2 = 1
 |Title = Pilot
 |ShortSummary = Pilot summary with [[a link|a label]].
}}
{{Episode list/sublist|Test Show season 1
 |EpisodeNumber = 2
 |EpisodeNumber2 = 2
 |Title = No summary
 |ShortSummary =
}}"""

_MINISERIES = """'''Mini''' is a miniseries.
== Premise ==
A disaster.
== Episodes ==
{{Episode table |episodes =
{{Episode list |EpisodeNumber = 1 |Title = One |ShortSummary = First.}}
{{Episode list |EpisodeNumber = 2 |Title = Two |ShortSummary = Second.}}
}}
"""


class _FakeWiki:
    """Stands in for MediaWikiAdapter. Serves set pages by title."""

    def __init__(
        self,
        source: str,
        pages: dict[str, str],
        search_hit: str | None = None,
        error: ProviderError | None = None,
    ) -> None:
        """Set up the fake.

        Args:
            source: The site's name.
            pages: Each page's source text, by title.
            search_hit: The title every search finds.
            error: Raised by every call, if given.
        """
        self.source = source
        self.pages = pages
        self.search_hit = search_hit
        self.error = error
        self.calls: list[tuple[str, str]] = []

    def search_page(self, wiki: str, query: str) -> WikiPage | None:
        """Record the search and return the set hit.

        Args:
            wiki: The wiki's name.
            query: The search text.

        Returns:
            The hit, or None.
        """
        self.calls.append((wiki, query))
        return self._read(self.search_hit) if self.search_hit else None

    def find_article(
        self, wiki: str, title: str, search_filter: str, limit: int
    ) -> WikiPage | None:
        """Record the search and return the set hit.

        Args:
            wiki: The wiki's name.
            title: The title.
            search_filter: The filter.
            limit: The most hits.

        Returns:
            The hit, or None.
        """
        return self.search_page(wiki, f"{title} {search_filter}")

    def fetch_page(self, wiki: str, title: str) -> WikiPage | None:
        """Record the lookup and return the page with that title.

        Args:
            wiki: The wiki's name.
            title: The title.

        Returns:
            The page, or None.
        """
        self.calls.append((wiki, title))
        return self._read(title) if title in self.pages else None

    def _read(self, title: str) -> WikiPage:
        """Return a set page, or raise the set error.

        Args:
            title: The title.

        Returns:
            The page.
        """
        if self.error:
            raise self.error
        return WikiPage(
            source=self.source,
            url=f"https://{self.source}.test/{title}",
            fetched_at=_FETCHED_AT,
            title=title,
            wikitext=self.pages[title],
        )


def _make_service(
    wikipedia: _FakeWiki, fandom: _FakeWiki | None = None, **settings: Any
) -> PlotService:
    """Return a service over the fakes.

    Args:
        wikipedia: The fake Wikipedia.
        fandom: The fake Fandom. Has no pages if not given.
        settings: Settings fields to replace.

    Returns:
        The service.
    """
    return PlotService(
        cast(MediaWikiAdapter, wikipedia),
        cast(MediaWikiAdapter, fandom or _FakeWiki("fandom", {})),
        make_settings(**settings),
    )


def _make_show() -> _FakeWiki:
    """Return a Wikipedia with the test show's article, list and season 1."""
    pages = {
        "Test Show": _ARTICLE,
        "List of Test Show episodes": _LISTING,
        "Test Show season 1": _SEASON_1,
    }
    return _FakeWiki("wikipedia", pages, search_hit="Test Show")


def _read_episodes(items: list[Any]) -> list[tuple[int, int, str]]:
    """Return each episode's season, number and title.

    Args:
        items: A result's items.

    Returns:
        The episodes.
    """
    return [(i.season, i.episode, i.title) for i in items if isinstance(i, EpisodePlot)]


def test_series_reads_plot_and_every_season() -> None:
    """The premise comes first, then each season's summaries in order.

    Season 1 comes from the page the list pulls in. Specials and other
    media are left out, as are episodes without a summary.
    """
    result = _make_service(_make_show()).find_plot("Test Show", "series")
    assert result.error is None and result.warnings == []
    plot = result.items[0]
    assert isinstance(plot, Plot)
    assert (plot.section, plot.text) == ("Premise", "A teacher turns to crime.")
    assert _read_episodes(result.items) == [
        (1, 1, "Pilot"),
        (2, 1, "Third"),
        (2, 2, "Fourth"),
    ]
    pilot = result.items[1]
    assert isinstance(pilot, EpisodePlot)
    assert pilot.summary == "Pilot summary with a label."
    assert pilot.url == "https://wikipedia.test/Test Show season 1"
    assert result.sources_used == ["wikipedia"]


def test_series_filters_seasons_and_episodes() -> None:
    """Only the asked range is read. Other season pages are not fetched."""
    wikipedia = _make_show()
    service = _make_service(wikipedia)
    result = service.find_plot("Test Show", "series", season_start=2, episode_start=2)
    assert _read_episodes(result.items) == [(2, 2, "Fourth")]
    assert ("en", "Test Show season 1") not in wikipedia.calls


def test_series_season_end_from_one() -> None:
    """An end without a start counts from season 1."""
    result = _make_service(_make_show()).find_plot("Test Show", "series", season_end=1)
    assert _read_episodes(result.items) == [(1, 1, "Pilot")]


def test_episode_limit() -> None:
    """Episodes past the limit are cut, with a note on where it stopped."""
    service = _make_service(_make_show(), plot_episodes_max=2)
    result = service.find_plot("Test Show", "series")
    assert _read_episodes(result.items) == [(1, 1, "Pilot"), (2, 1, "Third")]
    assert result.warnings == [
        "Stopped at season 2 episode 1, the limit of 2. "
        "Ask for a smaller range for more."
    ]


def test_season_limit() -> None:
    """Seasons past the limit are not read, with a note."""
    result = _make_service(_make_show(), plot_seasons_max=1).find_plot(
        "Test Show", "series"
    )
    assert _read_episodes(result.items) == [(1, 1, "Pilot")]
    assert result.warnings == [
        "Stopped after season 1, the limit of 1 seasons. "
        "Ask for a season range for more."
    ]


def test_miniseries_reads_its_own_table() -> None:
    """Without a list of episodes, the article's table is season 1."""
    wikipedia = _FakeWiki("wikipedia", {"Mini": _MINISERIES}, search_hit="Mini")
    result = _make_service(wikipedia).find_plot("Mini", "series")
    assert _read_episodes(result.items) == [(1, 1, "One"), (1, 2, "Two")]


def test_movie_searches_with_filter() -> None:
    """A movie's search uses the film filter. Seasons are ignored."""
    page = "== Plot ==\nA [[thief]] enters dreams."
    wikipedia = _FakeWiki("wikipedia", {"Inception": page}, search_hit="Inception")
    fandom = _FakeWiki("fandom", {})
    result = _make_service(wikipedia, fandom).find_plot(
        "Inception", "movie", season_start=1
    )
    assert wikipedia.calls == [("en", 'Inception hastemplate:"Infobox film"')]
    assert fandom.calls == []
    assert [i.text for i in result.items if isinstance(i, Plot)] == [
        "A thief enters dreams."
    ]
    assert result.warnings == ["Seasons and episodes apply only to a series. Ignored."]


def test_falls_back_to_fandom() -> None:
    """Without a Wikipedia plot, the guessed Fandom wiki is searched."""
    wikipedia = _FakeWiki("wikipedia", {})
    page = "== Synopsis ==\nCobb plants an idea."
    fandom = _FakeWiki("fandom", {"Inception (film)": page}, "Inception (film)")
    result = _make_service(wikipedia, fandom).find_plot("Inception!", "movie")
    assert fandom.calls == [("inception", "Inception!")]
    [plot] = result.items
    assert isinstance(plot, Plot)
    assert (plot.source, plot.section) == ("fandom", "Synopsis")
    assert result.sources_used == ["wikipedia", "fandom"]


def test_plot_text_limit() -> None:
    """A long plot is cut, with a note."""
    wikipedia = _FakeWiki("wikipedia", {"Mini": _MINISERIES}, search_hit="Mini")
    result = _make_service(wikipedia, plot_text_max_chars=5).find_plot("Mini", "movie")
    [plot] = result.items
    assert isinstance(plot, Plot) and plot.text == "A dis"
    assert result.warnings == ["The Premise section was cut to its first 5 chars."]


def test_movie_reads_cast_after_plot() -> None:
    """The article's cast list follows the plot, with its subsections."""
    page = """== Plot ==
Cobb plants an idea.
== Cast ==
* [[Leonardo DiCaprio]] as Dom Cobb, a thief
=== Supporting ===
* [[Michael Caine]] as Stephen Miles, Cobb's father-in-law
"""
    wikipedia = _FakeWiki("wikipedia", {"Inception": page}, search_hit="Inception")
    result = _make_service(wikipedia).find_plot("Inception", "movie")
    plot, cast_list = result.items
    assert isinstance(plot, Plot) and isinstance(cast_list, Plot)
    assert plot.section == "Plot"
    assert cast_list.section == "Cast"
    assert cast_list.text == (
        "* Leonardo DiCaprio as Dom Cobb, a thief\n\n"
        "Supporting\n"
        "* Michael Caine as Stephen Miles, Cobb's father-in-law"
    )


def test_cast_text_limit() -> None:
    """A long cast list is cut, with a note."""
    page = "== Plot ==\nA heist.\n== Cast ==\n* Someone as Somebody\n"
    wikipedia = _FakeWiki("wikipedia", {"Heist": page}, search_hit="Heist")
    result = _make_service(wikipedia, cast_text_max_chars=4).find_plot("Heist", "movie")
    cast_list = result.items[1]
    assert isinstance(cast_list, Plot) and cast_list.text == "* So"
    assert result.warnings == ["The Cast section was cut to its first 4 chars."]


def test_every_source_failed() -> None:
    """When every call fails, the result is an error naming each failure."""
    wikipedia = _FakeWiki(
        "wikipedia", {"X": ""}, "X", ProviderError("wikipedia", "timeout")
    )
    fandom = _FakeWiki("fandom", {"X": ""}, "X", ProviderError("fandom", "not found"))
    result = _make_service(wikipedia, fandom).find_plot("X", "series")
    assert result.error == "wikipedia failed: timeout; fandom failed: not found"


def test_rejects_bad_input() -> None:
    """An unknown kind or a backwards range is an error, with no calls."""
    wikipedia = _make_show()
    service = _make_service(wikipedia)
    assert service.find_plot("Test Show", "book").error == (
        "Unknown kind 'book'. Use one of movie, series."
    )
    result = service.find_plot("Test Show", "series", season_start=3, season_end=1)
    assert result.error is not None and "start must not be after" in result.error
    assert wikipedia.calls == []
