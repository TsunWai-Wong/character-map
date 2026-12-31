"""MediaWiki API: page text and page images. Serves Wikipedia and Fandom."""

import re

from src.core.cache import Fetched
from src.core.errors import ProviderError, guard_parsing
from src.core.http import HttpClient, ParamValue
from src.core.schema import Photo, WikiPage


class MediaWikiAdapter:
    """Searches and reads pages on the wikis of one MediaWiki site."""

    def __init__(self, http: HttpClient, api_url: str, photo_size_px: int) -> None:
        """Set up the adapter.

        Args:
            http: The client for the site's API.
            api_url: The API's URL, with {wiki} where the wiki's name goes,
                such as the Wikipedia language or the Fandom subdomain.
            photo_size_px: The longest side of an image, as originals can take
                megabytes.
        """
        self.source = http.source
        self._http = http
        self._api_url = api_url
        self._photo_size_px = photo_size_px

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

    def find_article(
        self, wiki: str, title: str, search_filter: str, limit: int
    ) -> WikiPage | None:
        """Find the article about a title and read its source text.

        The top hit can be another title, such as "Dark Shadows" for "Dark".
        So the hits named exactly like the title win, with or without an
        ending such as "(TV series)". The longest of them is mostly the best
        known. Without one, the top hit is read.

        Args:
            wiki: The wiki's name, such as "en".
            title: The title, such as "Dark".
            search_filter: Added to the search, to find one kind of article.
            limit: The maximum number of hits to look at.

        Returns:
            The page, or None if nothing matches.

        Raises:
            ProviderError: A call failed or a reply was malformed.
        """
        params: dict[str, ParamValue] = {
            "action": "query",
            "format": "json",
            "formatversion": 2,
            "list": "search",
            "srsearch": f"{title} {search_filter}",
            "srnamespace": 0,
            "srlimit": limit,
            "srprop": "size",
        }
        fetched = self._http.get_json(self._find_api_url(wiki), params)
        wanted = title.strip().casefold()
        with guard_parsing(self.source):
            hits = fetched.data["query"]["search"]
            if not hits:
                return None
            exact = []
            for hit in hits:
                name = hit["title"].casefold()
                if wanted in (name, re.sub(r"\s*\([^)]*\)$", "", name)):
                    exact.append(hit)
            best = max(exact, key=lambda hit: hit["size"]) if exact else hits[0]
            page_title = best["title"]
        return self.fetch_page(wiki, page_title)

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

    def fetch_photos(
        self, wiki: str, titles: list[str], skip_categories: list[str]
    ) -> dict[str, Photo]:
        """Return the main image of each page with one of these titles.

        One request covers them all. Redirects are followed, so an alias such
        as "Saul Goodman" finds the "Jimmy McGill" page.

        Args:
            wiki: The wiki's name, such as "breakingbad".
            titles: The pages' titles, such as character names. The API takes
                at most 50.
            skip_categories: Words that no category of a page may contain,
                such as "disambig". Case is ignored.

        Returns:
            The images, by the title that was asked for. Titles without a page
            or an image are left out.

        Raises:
            ProviderError: The call failed or the reply was malformed.
        """
        fetched = self._query_photos(
            wiki, {"titles": "|".join(titles), "redirects": 1, "pilimit": "max"}
        )
        pages = self._read_photos(fetched, skip_categories, has_category=False)
        photos = {photo.name: photo for photo in pages}
        with guard_parsing(self.source):
            query = fetched.data.get("query", {})
            moves = [*query.get("normalized", []), *query.get("redirects", [])]
            moved = {move["from"]: move["to"] for move in moves}
        found = {}
        for title in titles:
            # A title can be normalized first, then redirected.
            page = moved.get(title, title)
            page = moved.get(page, page)
            if page in photos:
                found[title] = photos[page]
        return found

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
        fetched = self._query_photos(wiki, params)
        return self._read_photos(fetched, categories, has_category=True)

    def _query_photos(self, wiki: str, params: dict[str, ParamValue]) -> Fetched:
        """Ask for pages with their main image, URL and categories.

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
            "prop": "pageimages|info|categories",
            "piprop": "thumbnail",
            "pithumbsize": self._photo_size_px,
            "inprop": "url",
            "cllimit": "max",
        }
        return self._http.get_json(self._find_api_url(wiki), {**base, **params})

    def _read_photos(
        self, fetched: Fetched, categories: list[str], has_category: bool
    ) -> list[Photo]:
        """Return the main image of each page that fits.

        Args:
            fetched: The reply.
            categories: Words to look for in a page's categories. Case is
                ignored.
            has_category: Whether a page must have such a category, or must not.

        Returns:
            The images, in the reply's page order.

        Raises:
            ProviderError: The reply was malformed.
        """
        words = [word.casefold() for word in categories]
        with guard_parsing(self.source):
            # No "query" key means no match. Search pages come in any order.
            pages = fetched.data.get("query", {}).get("pages", [])
            photos = []
            for page in sorted(pages, key=lambda page: page.get("index", 0)):
                names = [c["title"].casefold() for c in page.get("categories", [])]
                if not page.get("thumbnail"):
                    continue
                found = any(word in name for word in words for name in names)
                if found != has_category:
                    continue
                photos.append(
                    Photo(
                        source=self.source,
                        url=page["fullurl"],
                        fetched_at=fetched.fetched_at,
                        name=page["title"],
                        image_url=page["thumbnail"]["source"],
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
