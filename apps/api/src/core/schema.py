"""The common schema every adapter and service returns."""

import datetime as dt
from typing import Any

from pydantic import BaseModel, Field, SerializeAsAny

JsonObject = dict[str, Any]


class Item(BaseModel):
    """Fields every returned item carries."""

    source: str
    url: str
    fetched_at: dt.datetime


class ToolResult[T: Item](BaseModel):
    """What a tool returns to the model."""

    # SerializeAsAny keeps each subclass's fields in the JSON.
    items: list[SerializeAsAny[T]] = Field(default_factory=list)
    sources_used: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    error: str | None = None


class WikiPage(Item):
    """A wiki page's source text. `url` is the page."""

    title: str
    wikitext: str


class Photo(Item):
    """A photo of something named on a page. `url` is the page."""

    name: str
    image_url: str


class CharacterPhoto(Photo):
    """A character's photo. `character` is the name that was asked for."""

    character: str


class Plot(Item):
    """A plot or cast section from one article. `url` is the article."""

    title: str
    section: str
    text: str


class EpisodePlot(Item):
    """One episode's summary. `url` is the page with the episode table."""

    season: int
    episode: int
    title: str
    summary: str


def parse_int(value: str | int | None) -> int | None:
    """Read a number that an API may send as text.

    Args:
        value: The value to read.

    Returns:
        The number, or None if it is missing or invalid.
    """
    try:
        return int(value) if value is not None else None
    except ValueError:
        return None
