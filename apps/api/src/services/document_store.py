"""Save, load and delete the documents users attach, on the local disk."""

import re
import shutil
import time
import uuid
from pathlib import Path, PurePosixPath

from pydantic import BaseModel, ValidationError

from agent.event_store import Event, RunState
from src.services.document_text import count_words

# The session log's event for a document attached to the chat.
DOCUMENT_ATTACHED = "document_attached"


class DocumentMeta(BaseModel):
    """What the app knows about one uploaded document."""

    id: str
    name: str
    thread_id: str
    lines: int
    words: int
    created_at: float
    # The reader's notes on the lines read so far, and how many that is. A read
    # that failed on a later part goes on from there.
    summary: str = ""
    read_lines: int = 0

    @property
    def is_read(self) -> bool:
        """Say whether the reader has been through every line."""
        return self.read_lines >= self.lines

    def describe(self) -> str:
        """Return its name and size, as in "`novel.txt`: 2 lines, about 6 words"."""
        words = round(self.words, -3) if self.words >= 1000 else self.words
        return f"`{self.name}`: {self.lines:,} lines, about {words:,} words"


def list_attached(state: RunState) -> dict[str, Event]:
    """Return the chat's documents by name, each the newest one attached.

    Args:
        state: A run of the chat.

    Returns:
        The documents' attach events. Each key is the document id, and its
        data has the name and the user id.
    """
    return {
        event.data["name"]: event
        for event in state.event_store.list_events(DOCUMENT_ATTACHED)
    }


class DocumentStore:
    """Keep each document in <root>/<user id>/<document id>/.

    The folder has the uploaded file, its text with one paragraph per line, and
    meta.json, which is written last.
    """

    def __init__(self, root: Path) -> None:
        """Set the folder that holds every user's documents."""
        self._root = root

    def save_document(
        self, user_id: str, thread_id: str, name: str, data: bytes, lines: list[str]
    ) -> DocumentMeta:
        """Save a document and its text.

        Args:
            user_id: The user who uploaded it.
            thread_id: The chat it belongs to.
            name: The file name.
            data: The file.
            lines: Its paragraphs.

        Returns:
            Its meta.
        """
        text = "\n".join(lines)
        meta = DocumentMeta(
            id=uuid.uuid4().hex,
            name=name,
            thread_id=thread_id,
            lines=len(lines),
            words=count_words(text),
            created_at=time.time(),
        )
        folder = self._root / user_id / meta.id
        folder.mkdir(parents=True)
        (folder / f"original{PurePosixPath(name).suffix.lower()}").write_bytes(data)
        (folder / "text.txt").write_text(text, encoding="utf-8")
        self.save_meta(user_id, meta)
        return meta

    def save_meta(self, user_id: str, meta: DocumentMeta) -> None:
        """Write a document's meta.json whole, so a crash never leaves half."""
        path = self._root / user_id / meta.id / "meta.json"
        temp = path.with_suffix(".tmp")
        temp.write_text(meta.model_dump_json(), encoding="utf-8")
        temp.replace(path)

    def load_meta(self, user_id: str, document_id: str) -> DocumentMeta | None:
        """Return a user's document, or None if the user has no such document.

        The id may come from the browser, so it is checked before it becomes a
        path.
        """
        if not re.fullmatch(r"[0-9a-f]{32}", document_id):
            return None
        return self._read_meta(self._root / user_id / document_id)

    def load_lines(self, user_id: str, document_id: str) -> list[str]:
        """Return a document's paragraphs."""
        text = (self._root / user_id / document_id / "text.txt").read_text("utf-8")
        return text.split("\n")

    def delete_document(self, user_id: str, document_id: str) -> None:
        """Delete a user's document, if the user has it."""
        if self.load_meta(user_id, document_id):
            shutil.rmtree(self._root / user_id / document_id)

    def delete_old(self, chats: set[tuple[str, str]], before: float) -> None:
        """Delete the documents saved before a time whose chat is gone.

        A folder without meta.json is a save that failed. Its age is its last
        change.

        Args:
            chats: The user and thread ids of the chats that still exist.
            before: A time from time.time().
        """
        for folder in self._root.glob("*/*/"):
            meta = self._read_meta(folder)
            saved = meta.created_at if meta else folder.stat().st_mtime
            chat = (folder.parent.name, meta.thread_id if meta else "")
            if saved < before and chat not in chats:
                shutil.rmtree(folder)
        for user in self._root.glob("*/"):
            if user.stat().st_mtime < before and not any(user.iterdir()):
                user.rmdir()

    @staticmethod
    def _read_meta(folder: Path) -> DocumentMeta | None:
        """Read a folder's meta.json, or None if it is missing or broken."""
        try:
            return DocumentMeta.model_validate_json((folder / "meta.json").read_bytes())
        except (OSError, ValidationError):
            return None
