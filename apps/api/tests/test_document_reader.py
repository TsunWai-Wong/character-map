"""Tests that new documents are read once, and their notes reach the model."""

import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from agent.agent import Agent
from agent.providers import (
    ChatChunk,
    ChatResponse,
    GeminiProvider,
    Message,
    ProviderUnavailable,
)
from agent.session import Session
from gen_ui.graph import GraphState
from src.main import build_agent
from src.services.document_store import DOCUMENT_ATTACHED, DocumentMeta, DocumentStore
from tests.fakes import make_settings, write_answer

Step = tuple[str, str, str, bool]
Call = tuple[str, list[str]]


def _script_model(
    monkeypatch: pytest.MonkeyPatch, *replies: str | Exception
) -> list[Call]:
    """Make the model give these replies in order. An exception is a failure.

    Returns:
        The system prompt and the messages of each call, as they are made.
    """
    calls: list[Call] = []
    queue = list(replies)

    def stream_chat(
        self: GeminiProvider, *, messages: list[Message], system: str, **kwargs: object
    ) -> Iterator[ChatChunk | ChatResponse]:
        calls.append((system, [message.text for message in messages]))
        reply = queue.pop(0)
        if isinstance(reply, Exception):
            raise reply
        yield ChatChunk(text=reply)
        yield ChatResponse(text=reply)

    monkeypatch.setattr(GeminiProvider, "stream_chat", stream_chat)
    return calls


def _make_agent(tmp_path: Path, **overrides: Any) -> Agent:
    """Build the agent, with its documents in tmp_path."""
    return build_agent(
        make_settings(
            documents_dir=tmp_path,
            gemini_api_key="test-key",
            llm_chain=[{"provider": "gemini", "model": "gemini-test"}],
            **overrides,
        )
    )


def _attach(
    session: Session,
    store: DocumentStore,
    name: str,
    lines: list[str] | None = None,
) -> DocumentMeta:
    """Attach a document, of two lines unless told, to the chat of the session."""
    lines = lines or ["One.", "Two."]
    meta = store.save_document("ann", session.id, name, b"", lines)
    session.event_store.append_event(
        "attach", "run", DOCUMENT_ATTACHED, key=meta.id, name=name, user_id="ann"
    )
    return meta


def _run(agent: Agent, session: Session, steps: list[Step]) -> str:
    """Run the agent on a message of the chat, and collect the steps it shows."""

    def show(kind: str, doing: str, done: str, failed: bool) -> None:
        steps.append((kind, doing, done, failed))

    state = session.begin_run("Map it.")
    state.shared_state = GraphState()
    state.send_step = show
    return agent.run_loop("Map it.", state=state)


def _read_summary(store: DocumentStore, meta: DocumentMeta) -> str:
    """Return the notes saved with a document."""
    saved = store.load_meta("ann", meta.id)
    assert saved
    return saved.summary


def test_new_document_is_read_once_and_noted(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The reader sees the numbered lines. The notes are saved and reach the model."""
    calls = _script_model(
        monkeypatch,
        "Story. Anna loves Vronsky.",
        write_answer("Done."),
        write_answer("Again."),
    )
    agent, store, session = (
        _make_agent(tmp_path),
        DocumentStore(tmp_path),
        Session.begin_session("ann"),
    )
    meta = _attach(session, store, "novel.txt")
    steps: list[Step] = []

    answer = _run(agent, session, steps)

    assert answer == "Done."
    reader_system, [brief] = calls[0]
    assert "write notes on it for another agent" in reader_system
    assert "Write notes on `novel.txt`." in brief
    assert "1| One.\n2| Two." in brief
    assert _read_summary(store, meta) == "Story. Anna loves Vronsky."
    notes = (
        "[Notes on the document]\n`novel.txt`: 2 lines, about 2 words.\n\n"
        "Story. Anna loves Vronsky."
    )
    system = calls[1][0]
    assert system.index(notes) < system.index("Characters in the graph")
    assert steps == [
        ("document", "Reading novel.txt", "", False),
        ("document", "Reading novel.txt", "Read novel.txt", False),
    ]

    steps.clear()
    assert _run(agent, session, steps) == "Again."
    assert len(calls) == 3
    assert notes in calls[2][0]
    assert steps == []


def test_unreadable_document_stops_the_run_and_is_read_again(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A failed reading shows as a failed step, and the next message tries again."""
    calls = _script_model(
        monkeypatch, ProviderUnavailable("down"), "Notes.", write_answer("Done.")
    )
    agent, store, session = (
        _make_agent(tmp_path),
        DocumentStore(tmp_path),
        Session.begin_session("ann"),
    )
    meta = _attach(session, store, "novel.txt")
    steps: list[Step] = []

    answer = _run(agent, session, steps)

    assert answer == "Couldn't read the document. Send your message again in a minute."
    assert len(calls) == 1
    assert steps == [
        ("document", "Reading novel.txt", "", False),
        ("document", "Reading novel.txt", "", True),
    ]
    assert _read_summary(store, meta) == ""

    assert _run(agent, session, []) == "Done."
    assert _read_summary(store, meta) == "Notes."


def test_documents_are_read_one_after_another(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Each gets its own reader call, in one step, and both have notes."""
    calls = _script_model(monkeypatch, "Notes A.", "Notes B.", write_answer("Done."))
    agent, store, session = (
        _make_agent(tmp_path),
        DocumentStore(tmp_path),
        Session.begin_session("ann"),
    )
    _attach(session, store, "a.txt")
    _attach(session, store, "b.txt")
    steps: list[Step] = []

    _run(agent, session, steps)

    assert "Write notes on `a.txt`." in calls[0][1][0]
    assert "Write notes on `b.txt`." in calls[1][1][0]
    assert "Notes A." in calls[2][0]
    assert "Notes B." in calls[2][0]
    assert steps == [
        ("document", "Reading a.txt", "", False),
        ("document", "Reading b.txt", "", False),
        ("document", "Reading b.txt", "Read a.txt, b.txt", False),
    ]


def test_chat_without_documents_is_left_alone(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """No reader runs, no step shows, and the prompt has no notes."""
    calls = _script_model(monkeypatch, write_answer("Done."))
    steps: list[Step] = []

    _run(_make_agent(tmp_path), Session.begin_session("ann"), steps)

    assert len(calls) == 1
    assert "[Notes on the document]\n" not in calls[0][0]
    assert steps == []


LONG = ["a" * 40, "b" * 40, "c" * 40]
# Each line is an estimated 16 tokens, so with 20 a part is one line.
PARTS = {"document_chunk_tokens": 20}


def test_long_document_is_read_in_parts_and_every_part_keeps_its_notes(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Each part gets only its own lines, numbered from the whole document.

    The notes of every part reach the model, so a later part cannot lose an
    earlier one's.
    """
    calls = _script_model(
        monkeypatch, "Notes 1.", "Notes 2.", "Notes 3.", write_answer("Done.")
    )
    agent = _make_agent(tmp_path, **PARTS)
    store, session = DocumentStore(tmp_path), Session.begin_session("ann")
    meta = _attach(session, store, "novel.txt", LONG)
    steps: list[Step] = []

    assert _run(agent, session, steps) == "Done."

    first, second, third = (briefs[0] for _, briefs in calls[:3])
    assert "[Input: novel.txt, lines 1 to 1 of 3]\n1| " + "a" * 40 in first
    assert "[Input: novel.txt, lines 2 to 2 of 3]\n2| " + "b" * 40 in second
    assert "[Input: novel.txt, lines 3 to 3 of 3]\n3| " + "c" * 40 in third
    assert all("Notes so far" not in brief for brief in (first, second, third))
    assert "Notes 1." not in second
    notes = (
        "## Lines 1 to 1\nNotes 1.\n\n"
        "## Lines 2 to 2\nNotes 2.\n\n"
        "## Lines 3 to 3\nNotes 3."
    )
    assert notes in calls[3][0]
    assert _read_summary(store, meta) == notes
    assert steps == [
        ("document", "Reading novel.txt (1 of 3)", "", False),
        ("document", "Reading novel.txt (2 of 3)", "", False),
        ("document", "Reading novel.txt (3 of 3)", "", False),
        ("document", "Reading novel.txt (3 of 3)", "Read novel.txt", False),
    ]


def test_failed_part_is_resumed_by_the_next_message(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The notes of the parts read are kept, and the next run resumes."""
    calls = _script_model(
        monkeypatch,
        "Notes 1.",
        ProviderUnavailable("down"),
        "Notes 2.",
        "Notes 3.",
        write_answer("Done."),
    )
    agent = _make_agent(tmp_path, **PARTS)
    store, session = DocumentStore(tmp_path), Session.begin_session("ann")
    meta = _attach(session, store, "novel.txt", LONG)
    steps: list[Step] = []

    answer = _run(agent, session, steps)

    assert answer == (
        "Read 1 of 3 parts of the document. Send your message again to continue."
    )
    assert steps[-1] == ("document", "Reading novel.txt (2 of 3)", "", True)
    assert _read_summary(store, meta) == "## Lines 1 to 1\nNotes 1."
    saved = store.load_meta("ann", meta.id)
    assert saved and saved.read_lines == 1

    steps.clear()
    assert _run(agent, session, steps) == "Done."

    assert len(calls) == 5
    assert "lines 2 to 2 of 3" in calls[2][1][0]
    assert "Notes 1." not in calls[2][1][0]
    assert _read_summary(store, meta) == (
        "## Lines 1 to 1\nNotes 1.\n\n"
        "## Lines 2 to 2\nNotes 2.\n\n"
        "## Lines 3 to 3\nNotes 3."
    )
    assert [step[1] for step in steps] == [
        "Reading novel.txt (2 of 3)",
        "Reading novel.txt (3 of 3)",
        "Reading novel.txt (3 of 3)",
    ]


def test_parts_wait_for_the_interval_between_reader_calls(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The reader waits before the second and third parts, not the first."""
    _script_model(
        monkeypatch, "Notes 1.", "Notes 2.", "Notes 3.", write_answer("Done.")
    )
    slept: list[float] = []
    monkeypatch.setattr(time, "sleep", slept.append)
    agent = _make_agent(tmp_path, document_chunk_interval_seconds=60.0, **PARTS)
    session = Session.begin_session("ann")
    _attach(session, DocumentStore(tmp_path), "novel.txt", LONG)

    _run(agent, session, [])

    assert len(slept) == 2
    assert all(59 < seconds <= 60 for seconds in slept)
