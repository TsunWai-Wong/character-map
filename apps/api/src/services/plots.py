"""Find the plot and cast of a movie or series, and a series' episodes."""

import re
from collections.abc import Sequence
from functools import partial

from src.adapters.mediawiki import MediaWikiAdapter
from src.config import Settings
from src.core.schema import EpisodePlot, Plot, ToolResult, WikiPage
from src.services.common import Attempt, build_result, guess_fandom_wiki, try_fetch
from src.services.wikitext import (
    clean_wikitext,
    find_templates,
    find_transclusions,
    read_section,
    split_sections,
)


class PlotService:
    """Reads plots from Wikipedia, falling back to Fandom.

    The cast list comes from the Wikipedia article only. Episode summaries
    come from the episode tables on Wikipedia's list of episodes, or on each
    season's page when the list pulls those in.
    """

    def __init__(
        self, wikipedia: MediaWikiAdapter, fandom: MediaWikiAdapter, settings: Settings
    ) -> None:
        """Set up the service.

        Args:
            wikipedia: Reads Wikipedia.
            fandom: Reads Fandom wikis.
            settings: Gives the language, search filters, section names and
                limits.
        """
        self._wikipedia = wikipedia
        self._fandom = fandom
        self._language = settings.wikipedia_language
        # Keyed by str, as the model may send any kind.
        self._search_filters: dict[str, str] = {
            kind: text for kind, text in settings.wikipedia_search_filters.items()
        }
        self._search_limit = settings.wikipedia_search_limit
        self._plot_sections = settings.plot_section_names
        self._cast_sections = settings.cast_section_names
        self._episode_sections = settings.episode_section_names
        words = "|".join(re.escape(word) for word in settings.season_heading_words)
        self._season_heading = re.compile(rf"(?:{words})\s+(\d+)\b", re.I)
        self._text_max_chars = settings.plot_text_max_chars
        self._cast_max_chars = settings.cast_text_max_chars
        self._seasons_max = settings.plot_seasons_max
        self._episodes_max = settings.plot_episodes_max

    def find_plot(
        self,
        title: str,
        kind: str,
        season_start: int | None = None,
        season_end: int | None = None,
        episode_start: int | None = None,
        episode_end: int | None = None,
        fandom_wiki: str | None = None,
    ) -> ToolResult[Plot | EpisodePlot]:
        """Find a plot and cast list and, for a series, its episode summaries.

        Args:
            title: The movie or series name.
            kind: movie or series. The model may send any text, so it is
                checked.
            season_start: The first season. From 1 if only the end is given.
            season_end: The last season. Defaults to season_start.
            episode_start: The first episode of each season.
            episode_end: The last episode. Defaults to episode_start.
            fandom_wiki: The Fandom subdomain. Guessed from the title if None.

        Returns:
            The plot, then the cast list, then the episodes in order. Sources
            that failed become warnings.
        """
        if kind not in self._search_filters:
            kinds = ", ".join(self._search_filters)
            return ToolResult(error=f"Unknown kind {kind!r}. Use one of {kinds}.")
        try:
            seasons = _read_range(season_start, season_end)
            episodes = _read_range(episode_start, episode_end)
        except ValueError as error:
            return ToolResult(error=str(error))

        notes: list[str] = []
        article = try_fetch(
            self._wikipedia.source, partial(self._find_article, title, kind)
        )
        attempts: list[Attempt[object]] = [article]
        plots = self._read_parts(article.items, self._plot_sections)
        if not plots:
            wiki = fandom_wiki or guess_fandom_wiki(title)
            fandom = try_fetch(
                self._fandom.source, partial(self._find_fandom_plot, wiki, title)
            )
            attempts.append(fandom)
            plots = list(fandom.items)
        if not plots:
            notes.append(
                "No plot section found. Check the title and kind, or pass fandom_wiki."
            )
        casts = self._read_parts(article.items, self._cast_sections)
        items: list[Plot | EpisodePlot] = [
            *(self._cut_text(p, self._text_max_chars, notes) for p in plots),
            *(self._cut_text(c, self._cast_max_chars, notes) for c in casts),
        ]

        if kind == "series" and article.items:
            found = self._find_episodes(
                article.items[0], seasons, episodes, attempts, notes
            )
            items.extend(found)
        elif kind == "movie" and (seasons or episodes):
            notes.append("Seasons and episodes apply only to a series. Ignored.")
        return build_result(items, attempts, notes)

    def _find_article(self, title: str, kind: str) -> list[WikiPage]:
        """Search Wikipedia for the movie's or series' article.

        Args:
            title: The movie or series name.
            kind: movie or series. Picks the search filter.

        Returns:
            The article, or nothing if none matches.

        Raises:
            ProviderError: A call failed.
        """
        page = self._wikipedia.find_article(
            self._language, title, self._search_filters[kind], self._search_limit
        )
        return [page] if page else []

    def _find_fandom_plot(self, wiki: str, title: str) -> list[Plot]:
        """Search a Fandom wiki for the title's page and read its plot.

        Args:
            wiki: The Fandom subdomain.
            title: The movie or series name.

        Returns:
            The plot, or nothing if no page or plot section is found.

        Raises:
            ProviderError: The call failed or the wiki does not exist.
        """
        page = self._fandom.search_page(wiki, title)
        return self._read_parts([page], self._plot_sections) if page else []

    @staticmethod
    def _read_parts(pages: Sequence[WikiPage], names: list[str]) -> list[Plot]:
        """Read the first section with one of the names from each page.

        Args:
            pages: The pages.
            names: The section headings to look for, best first.

        Returns:
            One section per page that has one, as plain text.
        """
        parts = []
        for page in pages:
            section = read_section(page.wikitext, names)
            text = clean_wikitext(section.body) if section else ""
            if section and text:
                parts.append(
                    Plot(
                        source=page.source,
                        url=page.url,
                        fetched_at=page.fetched_at,
                        title=page.title,
                        section=section.heading,
                        text=text,
                    )
                )
        return parts

    @staticmethod
    def _cut_text(part: Plot, max_chars: int, notes: list[str]) -> Plot:
        """Cut a section to the longest text the model is shown.

        Args:
            part: The section.
            max_chars: The longest text kept.
            notes: Gets a note if the text is cut.

        Returns:
            The section, cut if it was too long.
        """
        if len(part.text) <= max_chars:
            return part
        notes.append(
            f"The {part.section} section was cut to its first {max_chars} chars."
        )
        return part.model_copy(update={"text": part.text[:max_chars]})

    def _find_episodes(
        self,
        article: WikiPage,
        seasons: range | None,
        episodes: range | None,
        attempts: list[Attempt[object]],
        notes: list[str],
    ) -> list[EpisodePlot]:
        """Read episode summaries, season by season, up to the limits.

        Args:
            article: The series' Wikipedia article.
            seasons: The seasons to read, or None for all.
            episodes: The episodes to keep in each season, or None for all.
            attempts: Gets every call made.
            notes: Gets a note when a limit cuts the result or nothing is found.

        Returns:
            The episodes, in order.
        """
        listing = try_fetch(
            self._wikipedia.source, partial(self._find_listing, article)
        )
        attempts.append(listing)
        if not listing.items:
            return []
        page = listing.items[0]
        texts = self._list_seasons(page.wikitext)
        chosen = sorted(s for s in texts if seasons is None or s in seasons)

        found: list[EpisodePlot] = []
        for season in chosen[: self._seasons_max]:
            if len(found) > self._episodes_max:
                break
            attempt = try_fetch(
                self._wikipedia.source,
                partial(self._read_season, page, season, texts[season], episodes),
            )
            attempts.append(attempt)
            found.extend(attempt.items)
        if len(found) > self._episodes_max:
            last = found[self._episodes_max - 1]
            notes.append(
                f"Stopped at season {last.season} episode {last.episode}, the "
                f"limit of {self._episodes_max}. Ask for a smaller range for more."
            )
        elif len(chosen) > self._seasons_max:
            last_season = chosen[self._seasons_max - 1]
            notes.append(
                f"Stopped after season {last_season}, the limit of "
                f"{self._seasons_max} seasons. Ask for a season range for more."
            )
        elif not found:
            notes.append("No episode summaries found for the asked seasons.")
        return found[: self._episodes_max]

    def _find_listing(self, article: WikiPage) -> list[WikiPage]:
        """Find the page that holds the series' episode tables.

        Args:
            article: The series' Wikipedia article.

        Returns:
            The list of episodes named in the article's infobox, or else the
            article itself, as a miniseries has no list.

        Raises:
            ProviderError: The call failed.
        """
        link = re.search(
            r"\|\s*list_episodes\s*=\s*(?:\[\[)?([^\n|{}\[\]]+)", article.wikitext
        )
        if not link:
            return [article]
        page = self._wikipedia.fetch_page(self._language, link.group(1).strip())
        return [page or article]

    def _list_seasons(self, wikitext: str) -> dict[int, str]:
        """Find the source text of each season in a page's Episodes part.

        The part is a top-level Episodes or Season section. Inside it, a
        heading such as "Season 2 (2009)" starts a season. Text before the
        first season heading counts as season 1. Other headings, such as
        "Specials", are skipped.

        Args:
            wikitext: The page's source text.

        Returns:
            Each season's number and source text, in page order.
        """
        wanted = {name.casefold() for name in self._episode_sections}
        texts: dict[int, list[str]] = {}
        in_episodes = False
        season: int | None = None
        season_level = 0
        for section in split_sections(wikitext):
            match = self._season_heading.match(section.heading)
            number = int(match.group(1)) if match else None
            if section.level <= 2:
                heading = section.heading.casefold()
                in_episodes = section.level == 2 and (
                    number is not None or heading in wanted
                )
                season, season_level = number or 1, section.level
            elif number is not None or section.level <= season_level:
                season, season_level = number, section.level
            if in_episodes and season is not None:
                texts.setdefault(season, []).append(section.body)
        return {number: "".join(parts) for number, parts in texts.items()}

    def _read_season(
        self, page: WikiPage, season: int, text: str, episodes: range | None
    ) -> list[EpisodePlot]:
        """Read one season's episode table.

        Args:
            page: The page the season's text is on.
            season: The season's number.
            text: The season's source text.
            episodes: The episodes to keep, or None for all.

        Returns:
            The episodes that have a summary, in order.

        Raises:
            ProviderError: Fetching a season page the text pulls in failed.
        """
        names = ["Episode list", "Episode list/sublist"]
        templates = find_templates(text, names)
        for title in [] if templates else find_transclusions(text):
            season_page = self._wikipedia.fetch_page(self._language, title)
            if season_page:
                page = season_page
                templates = find_templates(season_page.wikitext, names)
                break

        found = []
        for position, params in enumerate(templates, start=1):
            number = (
                _read_number(params.get("EpisodeNumber2"))
                or _read_number(params.get("EpisodeNumber"))
                or position
            )
            summary = clean_wikitext(params.get("ShortSummary", ""))
            if not summary or (episodes is not None and number not in episodes):
                continue
            found.append(
                EpisodePlot(
                    source=page.source,
                    url=page.url,
                    fetched_at=page.fetched_at,
                    season=season,
                    episode=number,
                    title=clean_wikitext(params.get("Title", "")),
                    summary=summary,
                )
            )
        return found


def _read_range(start: int | None, end: int | None) -> range | None:
    """Turn the model's start and end into the numbers it asked for.

    Args:
        start: The first number. 1 if only the end is given.
        end: The last number. Defaults to start.

    Returns:
        The numbers, or None if neither was given.

    Raises:
        ValueError: The range counts from below 1 or ends before it starts.
    """
    if start is None and end is None:
        return None
    first = 1 if start is None else start
    last = first if end is None else end
    if first < 1 or last < first:
        raise ValueError("Ranges count from 1, and a start must not be after its end.")
    return range(first, last + 1)


def _read_number(value: str | None) -> int | None:
    """Read the number at the start of a template param, such as "12".

    Args:
        value: The param's raw value.

    Returns:
        The number, or None if there is none.
    """
    match = re.match(r"\d+", clean_wikitext(value or ""))
    return int(match.group()) if match else None
