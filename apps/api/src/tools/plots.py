"""The tool that finds a movie's or series' plot and cast."""

from collections.abc import Callable

from src.config import MediaKind
from src.services.plots import PlotService


def build_plot_tools(plots: PlotService) -> list[Callable[..., str]]:
    """Build the plot tools.

    Args:
        plots: The service behind the tools.

    Returns:
        The tools.
    """

    def find_plot(
        title: str,
        kind: MediaKind,
        fandom_wiki: str,
        season_start: int | None = None,
        season_end: int | None = None,
        episode_start: int | None = None,
        episode_end: int | None = None,
    ) -> str:
        """Find the plot and cast list of a movie or series from Wikipedia,
        or the plot from Fandom if Wikipedia has none. For a series, also find
        each episode's summary, for all seasons or only a range of seasons or
        episodes.

        Args:
            title: The movie or series name, such as "Breaking Bad".
            kind: movie or series.
            fandom_wiki: The subdomain of the Fandom wiki that covers the
                characters. A title in a franchise uses the franchise's wiki,
                such as "starwars" for "The Empire Strikes Back", and a
                Studio Ghibli movie uses "ghibli". Any other title mostly has
                its own, such as "breakingbad".
            season_start: Series only. The first season to include.
            season_end: Series only. The last season. Defaults to
                season_start, so give only season_start for one season.
            episode_start: Series only. The first episode of each season.
            episode_end: Series only. The last episode. Defaults to
                episode_start.

        Returns:
            The plot, the cast list and the episode summaries as ToolResult
            JSON.
        """
        return plots.find_plot(
            title,
            kind,
            season_start,
            season_end,
            episode_start,
            episode_end,
            fandom_wiki,
        ).model_dump_json()

    return [find_plot]
