"""Tests that documents are kept per user, and deleted once their chat is gone."""

import os
import time
from pathlib import Path

import pytest

from src.services.document_store import DocumentStore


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
