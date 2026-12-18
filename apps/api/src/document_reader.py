"""Read each document the user attached once, and give the agent its notes."""

import time

from agent.event_store import RunState
from agent.middleware import CONTINUE, Decision, Middleware, Stop
from agent.subagents import Mode, SubAgentRegistry, SubTask
from src.config import Settings
from src.services.document_store import DocumentMeta, DocumentStore, list_attached
from src.services.document_text import number_lines, split_lines


class DocumentReader(Middleware):
    """Before the first model call, read the chat's new documents.

    A reader sub-agent reads a document in parts of about `document_chunk_tokens`,
    one after another. Each part gets its own notes, and they are joined under
    the part's lines and saved with the document, so a later part cannot lose
    what an earlier one found. Every run puts the notes of all the chat's
    documents in the system prompt.
    """

    def __init__(
        self,
        settings: Settings,
        subagents: SubAgentRegistry,
        reader: str,
        store: DocumentStore,
    ) -> None:
        """Set up the middleware.

        Args:
            settings: Application settings.
            subagents: Where the reader is registered.
            reader: The reader's name in the registry.
            store: Where the documents are.
        """
        self._factors = settings.document_token_factors
        self._chunk_tokens = settings.document_chunk_tokens
        self._interval = settings.document_chunk_interval_seconds
        self._subagents = subagents
        self._reader = reader
        self._store = store

    def on_run_start(self, state: RunState, question: str) -> Decision:
        """Read the new documents, then give the run the notes on all of them.

        A part that fails stops the run. The next message goes on from there.

        Returns:
            Stop if a document cannot be read, else CONTINUE.
        """
        documents = [
            (event.data["user_id"], meta)
            for event in list_attached(state).values()
            if (meta := self._store.load_meta(event.data["user_id"], event.key))
        ]
        unread = [(user_id, meta) for user_id, meta in documents if not meta.is_read]
        names = ", ".join(meta.name for _, meta in unread)
        doing = f"Reading {names}"
        ended: float | None = None
        for user_id, meta in unread:
            lines = self._store.load_lines(user_id, meta.id)
            parts = split_lines(lines, self._factors, self._chunk_tokens)
            for number, (first, last) in enumerate(parts, 1):
                if last <= meta.read_lines:
                    continue
                doing = f"Reading {meta.name}"
                doing += f" ({number} of {len(parts)})" if len(parts) > 1 else ""
                self._show(state, doing)
                self._wait_turn(ended)
                first = max(first, meta.read_lines)
                result = self._subagents.start_agent(
                    self._reader,
                    self._write_brief(meta, lines, first, last),
                    state,
                    Mode.BLOCKING,
                ).get_result()
                ended = time.monotonic()
                if not result.ok:
                    self._show(state, doing, failed=True)
                    return Stop(self._write_failure(number, len(parts)))
                meta.summary += self._write_notes(
                    meta.summary, result.text, first, last, len(parts)
                )
                meta.read_lines = last
                self._store.save_meta(user_id, meta)
        if unread:
            self._show(state, doing, f"Read {names}")
        if documents:
            notes = "\n\n".join(
                f"{meta.describe()}.\n\n{meta.summary}" for _, meta in documents
            )
            state.system_notes = f"[Notes on the document]\n{notes}"
        return CONTINUE

    def _wait_turn(self, ended: float | None) -> None:
        """Wait until the interval since the last reader call ended.

        It counts from the end, so a call that took a while, or fell back to
        another model, cannot bring two calls into the same minute.

        Args:
            ended: When the last reader call ended, or None before the first.
        """
        if ended is not None:
            wait = self._interval - (time.monotonic() - ended)
            if wait > 0:
                time.sleep(wait)

    @staticmethod
    def _write_brief(
        meta: DocumentMeta, lines: list[str], first: int, last: int
    ) -> SubTask:
        """Give the reader a part, each line after its number in the document."""
        part = f"{meta.name}, lines {first + 1:,} to {last:,} of {len(lines):,}"
        return SubTask(
            task=f"Write notes on `{meta.name}`.",
            inputs={part: number_lines(lines[first:last], first + 1)},
        )

    @staticmethod
    def _write_notes(before: str, notes: str, first: int, last: int, parts: int) -> str:
        """Return what to add to the notes: a part's notes, under its lines."""
        if parts == 1:
            return notes
        heading = f"## Lines {first + 1:,} to {last:,}\n"
        return ("\n\n" if before else "") + heading + notes

    @staticmethod
    def _write_failure(number: int, total: int) -> str:
        """Say what was read, and what to do next.

        It leaves out the document's name, which the failed step above it shows.
        """
        if number == 1:
            return "Couldn't read the document. Send your message again in a minute."
        return (
            f"Read {number - 1} of {total} parts of the document. "
            "Send your message again to continue."
        )

    @staticmethod
    def _show(
        state: RunState, doing: str, done: str = "", failed: bool = False
    ) -> None:
        """Show the reading as a step, if anyone watches the run."""
        if state.send_step:
            state.send_step("document", doing, done, failed)
