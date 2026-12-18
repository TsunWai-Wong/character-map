"""Tests that the document tools read and search the chat's own documents."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from agent.event_store import RunState
from src.services.document_store import DOCUMENT_ATTACHED, DocumentStore
from src.tools.documents import build_document_tools
from tests.fakes import make_settings


def _attach(
    tmp_path: Path, lines: list[str], **overrides: Any
) -> tuple[Callable[..., str], Callable[..., str], RunState]:
    """Attach novel.txt with these lines to a chat.

    Returns:
        read_document, search_document, and a run of the chat.
    """
    store = DocumentStore(tmp_path)
    meta = store.save_document("ann", "chat-1", "novel.txt", b"", lines)
    state = RunState.begin_run("task")
    state.append_event(
        "run", DOCUMENT_ATTACHED, key=meta.id, name=meta.name, user_id="ann"
    )
    read, search = build_document_tools(store, make_settings(**overrides))
    return read, search, state


def test_read_gives_numbered_lines(tmp_path: Path) -> None:
    """Lines come as "N| text". The range is clamped to the document."""
    read, _, state = _attach(tmp_path, ["One.", "Two.", "Three."])

    assert read("novel.txt", 0, 2, state=state) == (
        "1| One.\n2| Two.\n[Lines 1 to 2 of 3.]"
    )
    assert read("novel.txt", 3, 99, state=state) == "3| Three.\n[Lines 3 to 3 of 3.]"
    assert read("novel.txt", 4, 5, state=state) == "novel.txt has 3 lines."


def test_read_stops_under_the_size_limit(tmp_path: Path) -> None:
    """It says where to go on, and cuts a line that alone is too long."""
    read, _, state = _attach(
        tmp_path, ["a" * 30, "b" * 30, "c" * 300], tool_output_max_chars=150
    )

    first = read("novel.txt", 1, 3, state=state)
    long = read("novel.txt", 3, 3, state=state)

    assert first.endswith(
        "[Stopped at line 2 to stay under the size limit. Read from line 3 next.]"
    )
    assert len(first) <= 150
    assert long.startswith("3| ccc")
    assert long.endswith("c…\n[Lines 3 to 3 of 3.]")
    assert len(long) <= 150


def test_search_spreads_its_hits(tmp_path: Path) -> None:
    """With many matches it shows some from first to last, and the count."""
    lines = [f"Line {n} of the book." for n in range(1, 101)]
    _, search, state = _attach(tmp_path, lines, document_search_hits_max=5)

    found = search("novel.txt", "book", state=state).splitlines()

    assert found[0].startswith("Matching lines: 100. These 5 are spread")
    assert [hit.split("|")[0] for hit in found[1:6]] == ["1", "26", "51", "75", "100"]
    assert found[-1].startswith("Line numbers are not part of the text")


def test_search_narrows_to_a_line_range(tmp_path: Path) -> None:
    """A range shows every match in it."""
    lines = [f"Line {n} of the book." for n in range(1, 101)]
    _, search, state = _attach(tmp_path, lines, document_search_hits_max=5)

    found = search("novel.txt", "book", 40, 42, state=state).splitlines()

    assert found[0] == "Matching lines: 3."
    assert found[1:4] == [
        "40| Line 40 of the book.",
        "41| Line 41 of the book.",
        "42| Line 42 of the book.",
    ]


def test_search_matches_quotes_and_shows_context(tmp_path: Path) -> None:
    """Curly and straight quotes match, and a long line shows its match."""
    line = "x" * 200 + " “Don’t,” she said. " + "y" * 200
    _, search, state = _attach(tmp_path, [line], document_search_context_chars=40)

    found = search("novel.txt", "\"Don't", state=state).splitlines()

    assert found[1].startswith("1| …") and found[1].endswith("…")
    assert "“Don’t,”" in found[1]


def test_search_of_a_bad_pattern_or_no_match(tmp_path: Path) -> None:
    """A bad pattern is searched as text. No match still says what to do."""
    _, search, state = _attach(tmp_path, ["Who (is) she?"])

    bad = search("novel.txt", "(is", state=state).splitlines()
    none = search("novel.txt", "Darcy", state=state).splitlines()

    assert bad[0].startswith("The pattern is not a valid regular expression")
    assert bad[2] == "1| Who (is) she?"
    assert none[0] == "No line matches."
    assert none[1].startswith("Line numbers are not part of the text")


def test_unknown_document_lists_the_chats(tmp_path: Path) -> None:
    """A wrong name says which documents the chat has."""
    read, _, state = _attach(tmp_path, ["One."])

    with pytest.raises(LookupError, match="This chat has: novel.txt"):
        read("book.txt", 1, 1, state=state)
