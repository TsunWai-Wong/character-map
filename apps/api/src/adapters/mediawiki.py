"""MediaWiki API: page text and page images. Serves Wikipedia and Fandom."""

import re

from src.core.cache import Fetched
from src.core.errors import ProviderError, guard_parsing
from src.core.http import HttpClient, ParamValue
from src.core.schema import Photo, WikiPage


class MediaWikiAdapter:
    """Searches and reads pages on the wikis of one MediaWiki site."""

    def __init__(self, http: HttpClient, api_url: str) -> None:
        """Set up the adapter.

        Args:
            http: The client for the site's API.
            api_url: The API's URL, with {wiki} where the wiki's name goes,
                such as the Wikipedia language or the Fandom subdomain.
        """
        self.source = http.source
        self._http = http
        self._api_url = api_url

    def search_page(self, wiki: str, query: str) -> WikiPage | None:
        """Find the best matching article and read its source text.

        Args:
            wiki: The wiki's name, such as "en" or "breakingbad".
            query: The search text. May use the wiki's search syntax.

        Returns:
            The page, or None if nothing matches.

        Raises:
            ProviderError: The call failed or the reply was malformed.
        """
        params: dict[str, ParamValue] = {
            "generator": "search",
            "gsrsearch": query,
            "gsrnamespace": 0,
            "gsrlimit": 1,
        }
        return self._read_page(self._query_pages(wiki, params))

    def fetch_page(self, wiki: str, title: str) -> WikiPage | None:
        """Read a page's source text, following redirects.

        Args:
            wiki: The wiki's name, such as "en" or "breakingbad".
            title: The page's title.

        Returns:
            The page, or None if it does not exist.

        Raises:
            ProviderError: The call failed or the reply was malformed.
        """
        params: dict[str, ParamValue] = {"titles": title, "redirects": 1}
        return self._read_page(self._query_pages(wiki, params))

    def fetch_photo(self, wiki: str, title: str, categories: list[str]) -> Photo | None:
        """Return the main image of the page with this title.

        Redirects are followed, so an alias such as "Saul Goodman" finds the
        "Jimmy McGill" page.

        Args:
            wiki: The wiki's name, such as "breakingbad".
            title: The page's title, such as a character name.
            categories: Words, one of which a category of the page must
                contain, such as "character". Case is ignored.

        Returns:
            The image, or None if there is no such page, it has no image or
            none of its categories match.

        Raises:
            ProviderError: The call failed or the reply was malformed.
        """
        params: dict[str, ParamValue] = {"titles": title, "redirects": 1}
        photos = self._query_photos(wiki, params, categories)
        return photos[0] if photos else None

    def search_photos(
        self, wiki: str, query: str, limit: int, categories: list[str]
    ) -> list[Photo]:
        """Search articles and return each one's main image.

        Args:
            wiki: The wiki's name, such as "breakingbad".
            query: The search text, such as a character name.
            limit: The maximum number of articles to look at.
            categories: Words, one of which a category of the page must
                contain, such as "character". Case is ignored.

        Returns:
            The images, best match first. Articles without an image or a
            matching category are skipped.

        Raises:
            ProviderError: The call failed or the reply was malformed.
        """
        params: dict[str, ParamValue] = {
            "generator": "search",
            "gsrsearch": query,
            "gsrnamespace": 0,
            "gsrlimit": limit,
        }
        return self._query_photos(wiki, params, categories)

    def _query_photos(
        self, wiki: str, params: dict[str, ParamValue], categories: list[str]
    ) -> list[Photo]:
        """Ask for pages with their main image, URL and categories.

        Args:
            wiki: The wiki's name.
            params: What picks the pages, such as titles or a search.
            categories: Words, one of which a category of the page must
                contain. Case is ignored.

        Returns:
            The images, in the reply's page order.

        Raises:
            ProviderError: The call failed or the reply was malformed.
        """
        base: dict[str, ParamValue] = {
            "action": "query",
            "format": "json",
            "formatversion": 2,
            "prop": "pageimages|info|categories",
            "piprop": "original",
            "inprop": "url",
            "cllimit": "max",
        }
        fetched = self._http.get_json(self._find_api_url(wiki), {**base, **params})
        words = [word.casefold() for word in categories]
        with guard_parsing(self.source):
            # No "query" key means no match. Search pages come in any order.
            pages = fetched.data.get("query", {}).get("pages", [])
            photos = []
            for page in sorted(pages, key=lambda page: page.get("index", 0)):
                names = [c["title"].casefold() for c in page.get("categories", [])]
                if not page.get("original"):
                    continue
                if not any(word in name for word in words for name in names):
                    continue
                photos.append(
                    Photo(
                        source=self.source,
                        url=page["fullurl"],
                        fetched_at=fetched.fetched_at,
                        name=page["title"],
                        image_url=page["original"]["source"],
                    )
                )
            return photos

    def _query_pages(self, wiki: str, params: dict[str, ParamValue]) -> Fetched:
        """Ask for pages with their source text and URL.

        Args:
            wiki: The wiki's name.
            params: What picks the pages, such as titles or a search.

        Returns:
            The raw reply.

        Raises:
            ProviderError: The call failed.
        """
        base: dict[str, ParamValue] = {
            "action": "query",
            "format": "json",
            "formatversion": 2,
            "prop": "revisions|info",
            "rvprop": "content",
            "rvslots": "main",
            "inprop": "url",
        }
        return self._http.get_json(self._find_api_url(wiki), {**base, **params})

    def _read_page(self, fetched: Fetched) -> WikiPage | None:
        """Turn a reply about one page into a WikiPage.

        Args:
            fetched: The reply.

        Returns:
            The page, or None if there is none or it is missing.

        Raises:
            ProviderError: The reply was malformed.
        """
        with guard_parsing(self.source):
            pages = fetched.data.get("query", {}).get("pages", [])
            if not pages or pages[0].get("missing") or "revisions" not in pages[0]:
                return None
            page = pages[0]
            return WikiPage(
                source=self.source,
                url=page["fullurl"],
                fetched_at=fetched.fetched_at,
                title=page["title"],
                wikitext=page["revisions"][0]["slots"]["main"]["content"],
            )

    def _find_api_url(self, wiki: str) -> str:
        """Return one wiki's API URL.

        The model can pick the wiki, so its name is checked before it goes
        into the host name.

        Args:
            wiki: The wiki's name.

        Returns:
            The URL.

        Raises:
            ProviderError: The name is not a plain subdomain.
        """
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", wiki):
            raise ProviderError(self.source, f"invalid wiki name {wiki!r}")
        return self._api_url.format(wiki=wiki)
