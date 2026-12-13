"""TMDB: movies and their cast, with photos of the actors."""

from src.core.errors import guard_parsing
from src.core.http import HttpClient
from src.core.schema import Photo


class TmdbAdapter:
    """Finds a movie's characters, with photos of the actors who play them."""

    def __init__(
        self, http: HttpClient, api_url: str, image_url: str, animation_genre: int
    ) -> None:
        """Set up the adapter.

        Args:
            http: The client for the API.
            api_url: The start of every request URL.
            image_url: The start of every image URL, with the size.
            animation_genre: The id of the animation genre.
        """
        self.source = http.source
        self._http = http
        self._api_url = api_url.rstrip("/")
        self._image_url = image_url.rstrip("/")
        self._animation_genre = animation_genre

    def fetch_cast_photos(self, movie: str) -> list[Photo]:
        """Find the best matching movie and its actors' photos.

        Args:
            movie: The movie's name.

        Returns:
            One photo per character, in billing order. Actors without a photo
            are skipped. Empty if no movie matches or it is animated.

        Raises:
            ProviderError: A call failed or a reply was malformed.
        """
        search = self._http.get_json(f"{self._api_url}/search/movie", {"query": movie})
        with guard_parsing(self.source):
            movies = search.data["results"]
            if not movies or self._animation_genre in movies[0]["genre_ids"]:
                return []
            url = f"{self._api_url}/movie/{movies[0]['id']}/credits"
        fetched = self._http.get_json(url, {})
        with guard_parsing(self.source):
            return [
                Photo(
                    source=self.source,
                    url=url,
                    fetched_at=fetched.fetched_at,
                    name=member["character"],
                    image_url=f"{self._image_url}{member['profile_path']}",
                )
                for member in fetched.data["cast"]
                if member["profile_path"]
            ]
