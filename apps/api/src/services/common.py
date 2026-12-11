"""Helpers every service shares."""

import re
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field

from src.core.errors import ProviderError
from src.core.schema import Item, ToolResult


@dataclass(frozen=True)
class Attempt[T]:
    """The outcome of one adapter call."""

    source: str
    items: Sequence[T] = field(default_factory=list)
    warning: str | None = None


def try_fetch[T](source: str, fetch: Callable[[], Sequence[T]]) -> Attempt[T]:
    """Run an adapter call, turning a provider failure into a warning.

    Args:
        source: The API being called.
        fetch: The adapter call.

    Returns:
        The items, or the reason there are none.
    """
    try:
        return Attempt(source, fetch())
    except ProviderError as exc:
        return Attempt(source, warning=str(exc))


def build_result[T: Item](
    items: Iterable[T],
    attempts: Sequence[Attempt[object]],
    notes: Sequence[str] = (),
) -> ToolResult[T]:
    """Build what a tool returns from the items and how the calls went.

    Args:
        items: The final items.
        attempts: Every adapter call that was made.
        notes: Hints for the model, such as what was left out or not found.

    Returns:
        The result. `error` is set only if every call failed.
    """
    failures = list(dict.fromkeys(a.warning for a in attempts if a.warning))
    used = list(dict.fromkeys(a.source for a in attempts if not a.warning))
    if not used:
        return ToolResult(error="; ".join(failures))
    return ToolResult(
        items=list(items), sources_used=used, warnings=[*failures, *notes]
    )


def guess_fandom_wiki(title: str) -> str:
    """Guess a title's Fandom wiki, as most are named after it.

    Args:
        title: The movie or series name, such as "Breaking Bad".

    Returns:
        The subdomain, such as "breakingbad".
    """
    return re.sub(r"[^a-z0-9]", "", title.casefold())
