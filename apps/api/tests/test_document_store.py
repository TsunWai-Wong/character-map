"""Tests that documents are kept per user, and deleted once their chat is gone."""

import os
import time
from pathlib import Path

import pytest

from agent.event_store import RunState
from src.services.document_store import (
    DOCUMENT_ATTACHED,
    DocumentMeta,
    DocumentStore,
    list_attached,
)


def test_saved_document_loads_for_its_user_only(tmp_path: Path) -> None:
    """The meta and lines load back. Other users and odd ids find nothing."""
    store = DocumentStore(tmp_path)

    meta = store.save_document("ann", "chat-1", "Novel.TXT", b"raw", ["One.", "Two."])

    assert store.load_meta("ann", meta.id) == meta
    assert (meta.lines, meta.words, meta.thread_id) == (2, 2, "chat-1")
    assert store.load_lines("ann", meta.id) == ["One.", "Two."]
    assert (tmp_path / "ann" / meta.id / "original.txt").read_bytes() == b"raw"
    assert store.load_meta("bob", meta.id) is None
    assert store.load_meta("ann", "0" * 32) is None
    assert store.load_meta("ann", f"../ann/{meta.id}") is None


def test_old_documents_go_once_their_chat_is_gone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Old folders of gone chats go, with failed saves and empty user folders."""
    store = DocumentStore(tmp_path)
    monkeypatch.setattr(time, "time", lambda: 100.0)
    gone = store.save_document("ann", "chat-1", "a.txt", b"", ["A."])
    live = store.save_document("ann", "chat-2", "b.txt", b"", ["B."])
    monkeypatch.setattr(time, "time", lambda: 200.0)
    young = store.save_document("ann", "chat-1", "c.txt", b"", ["C."])
    failed = tmp_path / "bob" / ("f" * 32)
    failed.mkdir(parents=True)
    os.utime(failed, (100, 100))
    empty = tmp_path / "cat"
    empty.mkdir()
    os.utime(empty, (100, 100))

    store.delete_old({("ann", "chat-2")}, before=150.0)

    assert store.load_meta("ann", gone.id) is None
    assert store.load_meta("ann", live.id) == live
    assert store.load_meta("ann", young.id) == young
    assert not failed.exists()
    assert not empty.exists()


def test_summary_is_saved_with_the_document(tmp_path: Path) -> None:
    """The notes load back, and a meta.json from before them loads with none."""
    store = DocumentStore(tmp_path)
    meta = store.save_document("ann", "chat-1", "a.txt", b"", ["One."])
    assert meta.summary == ""

    meta.summary = "Notes."
    store.save_meta("ann", meta)

    saved = store.load_meta("ann", meta.id)
    assert saved and saved.summary == "Notes."
    # No temporary file is left beside it.
    folder = tmp_path / "ann" / meta.id
    assert sorted(path.name for path in folder.iterdir()) == [
        "meta.json",
        "original.txt",
        "text.txt",
    ]
    old = meta.model_dump(exclude={"summary"})
    assert DocumentMeta.model_validate(old).summary == ""


def test_meta_says_its_size_in_round_words() -> None:
    """Words round to the thousand from 1,000 up."""
    meta = DocumentMeta(
        id="a",
        name="novel.txt",
        thread_id="c",
        lines=2061,
        words=121573,
        created_at=0,
    )

    assert meta.describe() == "`novel.txt`: 2,061 lines, about 122,000 words"
    assert meta.model_copy(update={"words": 999}).describe().endswith("about 999 words")


def test_chat_documents_are_listed_by_name_newest_first() -> None:
    """Attaching a name again replaces the older one, across runs of the chat."""
    first = RunState.begin_run("one")
    first.append_event(
        "run", DOCUMENT_ATTACHED, key="id-1", name="a.txt", user_id="ann"
    )
    first.append_event(
        "run", DOCUMENT_ATTACHED, key="id-2", name="b.txt", user_id="ann"
    )
    second = RunState.begin_run("two", event_store=first.event_store)
    second.append_event(
        "run", DOCUMENT_ATTACHED, key="id-3", name="a.txt", user_id="ann"
    )

    attached = list_attached(second)

    assert {name: event.key for name, event in attached.items()} == {
        "a.txt": "id-3",
        "b.txt": "id-2",
    }


def test_document_is_read_once_every_line_has_been() -> None:
    """The reading goes on from the lines read so far."""
    meta = DocumentMeta(
        id="a", name="n.txt", thread_id="c", lines=10, words=5, created_at=0
    )
    assert meta.read_lines == 0
    assert not meta.is_read

    meta.read_lines = 4
    assert not meta.is_read

    meta.read_lines = 10
    assert meta.is_read
