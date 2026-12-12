"""Send a model's reply and thoughts as AG-UI messages while they stream."""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from ag_ui.core import (
    ReasoningEndEvent,
    ReasoningMessageContentEvent,
    ReasoningMessageEndEvent,
    ReasoningMessageStartEvent,
    ReasoningStartEvent,
    TextMessageContentEvent,
    TextMessageEndEvent,
    TextMessageStartEvent,
)

from .providers import ChatChunk

if TYPE_CHECKING:
    from .agent import Emit


class ReplyStream:
    """Groups chunks into messages. Only one message is open at a time."""

    def __init__(self, emit: Emit) -> None:
        """Start with no open message.

        Args:
            emit: Receives the events.
        """
        self._emit = emit
        self._message_id = ""
        # What the open message holds. None means no message is open.
        self._is_thought: bool | None = None

    def add_chunk(self, chunk: ChatChunk) -> None:
        """Send a chunk, in a new message if it switches to or from thoughts."""
        if chunk.is_thought != self._is_thought:
            self.close_message()
            self._open_message(chunk.is_thought)
        content = (
            ReasoningMessageContentEvent
            if chunk.is_thought
            else TextMessageContentEvent
        )
        self._emit(content(message_id=self._message_id, delta=chunk.text))

    def close_message(self) -> None:
        """End the open message, if any. Clients need this before the run ends."""
        if self._is_thought is None:
            return
        if self._is_thought:
            self._emit(ReasoningMessageEndEvent(message_id=self._message_id))
            self._emit(ReasoningEndEvent(message_id=self._message_id))
        else:
            self._emit(TextMessageEndEvent(message_id=self._message_id))
        self._is_thought = None

    def _open_message(self, is_thought: bool) -> None:
        """Start a message of thoughts or of reply text."""
        self._is_thought = is_thought
        self._message_id = uuid.uuid4().hex
        if is_thought:
            self._emit(ReasoningStartEvent(message_id=self._message_id))
            self._emit(ReasoningMessageStartEvent(message_id=self._message_id))
        else:
            self._emit(
                TextMessageStartEvent(message_id=self._message_id, role="assistant")
            )
