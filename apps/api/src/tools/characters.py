"""The tool that finds character photos."""

from collections.abc import Callable

from src.config import MediaKind
from src.services.characters import CharacterService


def build_character_tools(photos: CharacterService) -> list[Callable[..., str]]:
    """Build the character tools.

    Args:
        photos: The service behind the tools.

    Returns:
        The tools.
    """

    def find_character_photos(
        title: str,
        kind: MediaKind,
        characters: list[str],
        fandom_wiki: str | None = None,
    ) -> str:
        """Find a photo of each character in a movie or series. Looks on
        the title's Fandom wiki first, then on TVmaze for a series.

        Args:
            title: The movie or series name, such as "Breaking Bad".
            kind: movie or series.
            characters: The character names, such as ["Walter White"].
            fandom_wiki: The Fandom wiki's subdomain, such as "breakingbad".
                Guessed from the title if not given.

        Returns:
            One item per character found, with `character` and `image_url`,
            as ToolResult JSON.
        """
        return photos.find_photos(
            title, kind, characters, fandom_wiki
        ).model_dump_json()

    return [find_character_photos]
