"""TVmaze: TV shows and their cast, with character photos."""

from src.core.errors import guard_parsing
from src.core.http import HttpClient, ParamValue
from src.core.schema import Photo


class TvmazeAdapter:
    """Finds a show's main characters and their photos."""

    def __init__(self, http: HttpClient, base_url: str) -> None:
        """Set up the adapter.

        Args:
            http: The client for the API.
            base_url: The start of every request URL.
        """
        self.source = http.source
        self._http = http
        self._base_url = base_url.rstrip("/")

    def fetch_cast_photos(self, show: str) -> list[Photo]:
        """Find the best matching show and its characters' photos.

        Args:
            show: The show's name.

        Returns:
            One photo per main character, in billing order. Characters
            without a photo are skipped.

        Raises:
            ProviderError: The call failed, no show matched, or the reply
                was malformed.
        """
        params: dict[str, ParamValue] = {"q": show, "embed": "cast"}
        fetched = self._http.get_json(f"{self._base_url}/singlesearch/shows", params)
        with guard_parsing(self.source):
            cast = fetched.data["_embedded"]["cast"]
            return [
                Photo(
                    source=self.source,
                    url=member["character"]["url"],
                    fetched_at=fetched.fetched_at,
                    name=member["character"]["name"],
                    image_url=member["character"]["image"].get("original")
                    or member["character"]["image"]["medium"],
                )
                for member in cast
                if member["character"].get("image")
            ]
