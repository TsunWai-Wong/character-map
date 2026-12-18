"""The tools that read and search the documents the user attached to the chat."""

import re
from collections.abc import Callable

from agent.event_store import RunState
from src.config import Settings
from src.services.document_store import DOCUMENT_ATTACHED, DocumentStore

# Curly quotes match straight ones. One character to one keeps the positions.
_QUOTES = str.maketrans("‘’‚‛“”„‟", "''''\"\"\"\"")


def build_document_tools(
    store: DocumentStore, settings: Settings
) -> list[Callable[..., str]]:
    """Build the document tools. Each needs the run's state to find the chat's.

    Args:
        store: Where the documents are.
        settings: Application settings.

    Returns:
        The tools.
    """
    max_chars = settings.tool_output_max_chars
    hits_max = settings.document_search_hits_max
    context = settings.document_search_context_chars

    def read_document(
        document: str, start_line: int, end_line: int, state: RunState
    ) -> str:
        """Read lines of a document the user attached. Each line is one
        paragraph. Read the lines around a search hit before you quote them.

        Args:
            document: The document's file name, such as "novel.txt".
            start_line: The first line to read, from 1.
            end_line: The last line to read.

        Returns:
            Each line as "N| text", and where to read next if it stopped early.
        """
        lines = _load_lines(store, state, document)
        first = max(start_line, 1)
        if first > len(lines):
            return f"{document} has {len(lines):,} lines."
        last = min(max(end_line, first), len(lines))
        # Room for the last line, so the output is never cut after it.
        room = max_chars - len(_write_stop(last)) - 1
        shown: list[str] = []
        size = 0
        for number in range(first, last + 1):
            line = f"{number}| {lines[number - 1]}"
            if shown and size + len(line) >= room:
                break
            shown.append(line if len(line) <= room else line[: room - 1] + "…")
            size += len(line) + 1
        end = first + len(shown) - 1
        if end < last:
            shown.append(_write_stop(end))
        else:
            shown.append(f"[Lines {first:,} to {end:,} of {len(lines):,}.]")
        return "\n".join(shown)

    def search_document(
        document: str,
        pattern: str,
        start_line: int | None = None,
        end_line: int | None = None,
        *,
        state: RunState,
    ) -> str:
        """Find the lines of a document the user attached that match a regular
        expression, ignoring case. With many matches, it shows some from across
        the document; give a line range to see every match in one part.

        Args:
            document: The document's file name, such as "novel.txt".
            pattern: A regular expression, such as "Anna|Vronsky".
            start_line: The first line to search. Defaults to the first.
            end_line: The last line to search. Defaults to the last.

        Returns:
            How many lines match, and some of them as "N| …text…".
        """
        lines = _load_lines(store, state, document)
        first = max(start_line or 1, 1)
        last = min(end_line or len(lines), len(lines))
        head = ""
        try:
            regex = re.compile(pattern.translate(_QUOTES), re.IGNORECASE)
        except re.error:
            regex = re.compile(re.escape(pattern.translate(_QUOTES)), re.IGNORECASE)
            head = "The pattern is not a valid regular expression, so it was "
            head += "searched as plain text.\n"
        hits = [
            (number, found)
            for number in range(first, last + 1)
            if (found := regex.search(lines[number - 1].translate(_QUOTES)))
        ]
        if not hits:
            head += "No line matches."
        elif len(hits) <= hits_max:
            head += f"Matching lines: {len(hits):,}."
        else:
            head += (
                f"Matching lines: {len(hits):,}. These {hits_max} are spread across "
                "them. Search a line range to see every match in one part."
            )
            step = (len(hits) - 1) / (hits_max - 1)
            hits = [hits[round(i * step)] for i in range(hits_max)]
        shown = []
        for number, found in hits:
            line = lines[number - 1]
            start = max((found.start() + found.end() - context) // 2, 0)
            cut = line[start : start + context]
            before = "…" if start > 0 else ""
            after = "…" if start + context < len(line) else ""
            shown.append(f"{number}| {before}{cut}{after}")
        footer = (
            "Line numbers are not part of the text, so a pattern cannot match "
            "them. Read the lines around a hit with read_document before you "
            "quote it."
        )
        return "\n".join([head, *shown, footer])

    return [read_document, search_document]


def _write_stop(end: int) -> str:
    """Say where read_document stopped early, and where to go on."""
    return (
        f"[Stopped at line {end:,} to stay under the size limit. "
        f"Read from line {end + 1:,} next.]"
    )


def _load_lines(store: DocumentStore, state: RunState, name: str) -> list[str]:
    """Return the paragraphs of the chat's newest document with this name.

    Raises:
        LookupError: The chat has no such document. The message lists its own.
    """
    attached = {
        event.data["name"]: event
        for event in state.event_store.list_events(DOCUMENT_ATTACHED)
    }
    event = attached.get(name)
    if event is None:
        names = ", ".join(attached) or "none"
        raise LookupError(f"No document named {name}. This chat has: {names}.")
    return store.load_lines(event.data["user_id"], event.key)
