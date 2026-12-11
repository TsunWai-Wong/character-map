"""Find photos of a movie's or series' characters."""

import re
from collections.abc import Sequence
from functools import partial
from typing import get_args

from src.adapters.mediawiki import MediaWikiAdapter
from src.adapters.tvmaze import TvmazeAdapter
from src.config import MediaKind, Settings
from src.core.schema import CharacterPhoto, Photo, ToolResult
from src.services.common import Attempt, build_result, guess_fandom_wiki, try_fetch


class CharacterService:
    """Finds character photos on the title's Fandom wiki, then on TVmaze.

    TVmaze only lists TV shows, so a movie uses Fandom alone.
    """

    def __init__(
        self, fandom: MediaWikiAdapter, tvmaze: TvmazeAdapter, settings: Settings
    ) -> None:
        """Set up the service.

        Args:
            fandom: Reads Fandom wikis.
            tvmaze: Reads TV casts.
            settings: Gives the search size and the most characters per call.
        """
        self._fandom = fandom
        self._tvmaze = tvmaze
        self._search_limit = settings.fandom_search_limit
        self._categories = settings.fandom_character_categories
        self._characters_max = settings.photo_characters_max

    def find_photos(
        self,
        title: str,
        kind: str,
        characters: list[str],
        fandom_wiki: str | None = None,
    ) -> ToolResult[CharacterPhoto]:
        """Find one photo per character.

        Args:
            title: The movie or series name.
            kind: movie or series. The model may send any text, so it is
                checked.
            characters: The character names.
            fandom_wiki: The Fandom subdomain. Guessed from the title if None.

        Returns:
            One photo per character found, in the asked order. Characters
            without a photo and sources that failed become warnings.
        """
        kinds = get_args(MediaKind)
        if kind not in kinds:
            return ToolResult(error=f"Unknown kind {kind!r}. Use one of {kinds}.")
        names = list(dict.fromkeys(name.strip() for name in characters if name.strip()))
        if not names:
            return ToolResult(error="Give at least one character name.")
        notes = []
        if len(names) > self._characters_max:
            notes.append(f"Only the first {self._characters_max} characters were used.")
            names = names[: self._characters_max]

        wiki = fandom_wiki or guess_fandom_wiki(title)
        attempts: list[Attempt[object]] = []
        cast: Attempt[Photo] | None = None
        photos = []
        missing = []
        for name in names:
            photo = None
            # A missing wiki fails the same way for every name.
            if not any(a.warning for a in attempts if a.source == self._fandom.source):
                fandom = try_fetch(
                    self._fandom.source, partial(self._find_on_fandom, wiki, name)
                )
                attempts.append(fandom)
                photo = fandom.items[0] if fandom.items else None
            if photo is None and kind == "series":
                if cast is None:
                    cast = try_fetch(
                        self._tvmaze.source,
                        partial(self._tvmaze.fetch_cast_photos, title),
                    )
                    attempts.append(cast)
                photo = _pick_photo(name, cast.items)
            if photo:
                photos.append(CharacterPhoto(**photo.model_dump(), character=name))
            else:
                missing.append(name)
        if missing:
            notes.append(f"No photo found for: {', '.join(missing)}.")
        return build_result(photos, attempts, notes)

    def _find_on_fandom(self, wiki: str, name: str) -> list[Photo]:
        """Find a character's photo on a Fandom wiki.

        The page with the exact name is trusted, as redirects cover aliases.
        A search hit must also match the name.

        Args:
            wiki: The Fandom subdomain.
            name: The character's name.

        Returns:
            The photo, or nothing if no character page matches.

        Raises:
            ProviderError: The call failed or the wiki does not exist.
        """
        photo = self._fandom.fetch_photo(wiki, name, self._categories)
        if photo is None:
            found = self._fandom.search_photos(
                wiki, name, self._search_limit, self._categories
            )
            photo = _pick_photo(name, found)
        return [photo] if photo else []


def _pick_photo(name: str, photos: Sequence[Photo]) -> Photo | None:
    """Pick the photo whose name matches a character's.

    A search returns its best guess even for a name it does not know, so
    each word of the asked name must start a word of the photo's name, as
    "Walt" does "Walter White". An exact match wins.

    Args:
        name: The asked name.
        photos: The candidates, best first.

    Returns:
        The photo, or None if no name matches.
    """
    wanted = name.casefold()
    exact = [photo for photo in photos if photo.name.casefold() == wanted]
    if exact:
        return exact[0]
    words = re.findall(r"\w+", wanted)
    for photo in photos:
        found = re.findall(r"\w+", photo.name.casefold())
        if all(any(word.startswith(w) for word in found) for w in words):
            return photo
    return None
