"""Find photos of a movie's or series' characters."""

import logging
import re
from collections.abc import Sequence
from functools import partial

from src.adapters.mediawiki import MediaWikiAdapter
from src.adapters.tvmaze import TvmazeAdapter
from src.config import MediaKind, Settings
from src.core.errors import ProviderError
from src.core.schema import Photo
from src.services.common import guess_fandom_wiki, try_fetch

logger = logging.getLogger(__name__)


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
            settings: Gives the search size, the category words and the most
                characters per call.
        """
        self._fandom = fandom
        self._tvmaze = tvmaze
        self._search_limit = settings.fandom_search_limit
        self._categories = settings.fandom_character_categories
        self._skip_categories = settings.fandom_skip_categories
        self._characters_max = settings.photo_characters_max

    def find_photos(
        self,
        title: str,
        kind: MediaKind,
        names: list[str],
        fandom_wiki: str | None = None,
    ) -> dict[str, str]:
        """Find one photo per character.

        Args:
            title: The movie or series name.
            kind: movie or series.
            names: The character names. Those without a letter or digit, and
                those past the limit, are ignored.
            fandom_wiki: The Fandom subdomain, if known.

        Returns:
            The image URLs, by name. Characters without a photo are left out.
        """
        # A name without a word would match any photo.
        names = [name for name in names if re.search(r"\w", name)]
        names = names[: self._characters_max]
        photos = self._find_on_fandom(title, names, fandom_wiki)
        missing = [name for name in names if name not in photos]
        if kind == "series" and missing:
            cast = try_fetch(
                self._tvmaze.source, partial(self._tvmaze.fetch_cast_photos, title)
            )
            for name in missing:
                if photo := _pick_photo(name, cast.items):
                    photos[name] = photo
        return {name: photo.image_url for name, photo in photos.items()}

    def _find_on_fandom(
        self, title: str, names: list[str], fandom_wiki: str | None
    ) -> dict[str, Photo]:
        """Find photos on the first of the title's likely wikis that exists.

        A page with the exact name is trusted, as redirects cover aliases.
        Only the names without one are searched for, one call each.

        Args:
            title: The movie or series name.
            names: The character names.
            fandom_wiki: The Fandom subdomain, if known.

        Returns:
            The photos, by name.
        """
        guess = guess_fandom_wiki(title)
        # "The Matrix" is on "matrix", but "The Office" is on "theoffice".
        wikis = [fandom_wiki or guess, guess, guess.removeprefix("the")]
        for wiki in dict.fromkeys(wikis):
            try:
                photos = self._fandom.fetch_photos(wiki, names, self._skip_categories)
            except ProviderError as error:
                logger.info("No photos from the wiki %r: %s", wiki, error)
                continue
            for name in names:
                if name not in photos:
                    search = partial(
                        self._fandom.search_photos,
                        wiki,
                        name,
                        self._search_limit,
                        self._categories,
                    )
                    hits = try_fetch(self._fandom.source, search).items
                    if photo := _pick_photo(name, hits):
                        photos[name] = photo
            return photos
        return {}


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
