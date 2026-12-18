"""Turn a run's events into the AG-UI events the chat panel reads."""

import json
import uuid
from collections.abc import Callable

from ag_ui.core import (
    BaseEvent,
    CustomEvent,
    ReasoningEndEvent,
    ReasoningMessageContentEvent,
    ReasoningMessageEndEvent,
    ReasoningMessageStartEvent,
    ReasoningStartEvent,
    StateDeltaEvent,
    StepFinishedEvent,
    StepStartedEvent,
    TextMessageContentEvent,
    TextMessageEndEvent,
    TextMessageStartEvent,
    ToolCallArgsEvent,
    ToolCallEndEvent,
    ToolCallResultEvent,
    ToolCallStartEvent,
)
from pydantic import ValidationError
from pydantic_core import from_json

from agent.agent import Agent, ModelCallStarted, RunEvent
from agent.event_store import RunState
from agent.middleware import Deny, Pause
from agent.models import JsonObject
from agent.providers import ChatChunk, ChatResponse, ToolCall, ToolResult, Usage

from .blocks import (
    AddPhotos,
    BlockAnswer,
    GraphBlock,
    MessageBlock,
    RemoveCharacter,
    RemoveGroup,
    read_blocks,
    read_text,
)
from .graph import (
    BlockSkipped,
    GraphState,
    apply_block,
    get_character_id,
    get_group_id,
)


class UiStream:
    """Sends one run to the panel. Only one message is open at a time."""

    def __init__(
        self,
        send: Callable[[BaseEvent], None],
        agent: Agent,
        run: RunState,
        graph: GraphState,
    ) -> None:
        """Start with no open message.

        Args:
            send: Receives the AG-UI events.
            agent: The agent, for its token budget and its guardrails.
            run: The run, which records the blocks that were skipped or held.
            graph: The graph on the board. The model's blocks change it.
        """
        self._send = send
        self._agent = agent
        self._run = run
        self._graph = graph
        self._message_id = ""
        # What the open message holds. None means no message is open.
        self._is_thought: bool | None = None
        # The latest model call's JSON so far, the text sent from it, and how
        # many of its blocks are done.
        self._answer_json = ""
        self._sent = ""
        self._blocks_done = 0
        # Whether a removal is on hold. Every block after it waits too.
        self._is_holding = False
        # The characters the model wants photos of.
        self.photo_ids: list[str] = []

    def send_event(self, event: RunEvent) -> None:
        """Send one event of the run."""
        match event:
            case ModelCallStarted():
                self._answer_json = self._sent = ""
                self._blocks_done = 0
                self._send(StepStartedEvent(step_name="model_call"))
            case ChatChunk(is_thought=True):
                self._send_chunk(event.text, is_thought=True)
            case ChatChunk():
                self._answer_json += event.text
                new_text = read_text(self._answer_json)[len(self._sent) :]
                if new_text:
                    self._send_chunk(new_text, is_thought=False)
                # A block is complete once the next one starts.
                self._apply_blocks(read_blocks(self._answer_json)[:-1])
            case ChatResponse():
                self._apply_last_block()
                self._close_message()
                self._send(StepFinishedEvent(step_name="model_call"))
                if event.usage:
                    self._send_context_usage(event.usage)
            case ToolCall():
                self._send_tool_call(event)
            case ToolResult():
                self._send(
                    ToolCallResultEvent(
                        message_id=uuid.uuid4().hex,
                        tool_call_id=event.call_id,
                        content=event.output,
                    )
                )

    def send_answer(self, answer: str) -> None:
        """Send the run's answer if it never streamed, such as a refusal."""
        if answer and answer != self._sent:
            self._send_chunk(answer, is_thought=False)
            self._close_message()

    def send_step(
        self, kind: str, doing: str, done: str = "", failed: bool = False
    ) -> None:
        """Show work of the server's own in the work log.

        Call it before the work, then again after it with what came of it.

        Args:
            kind: What the work is, such as "photos". It picks the icon.
            doing: The text during the work, such as "Looking for photos".
            done: The text after it, such as "Added 3 of 4 photos".
            failed: Whether the work failed. The step then shows as failed.
        """
        status = "failed" if failed else "done" if done else "active"
        step = {"id": kind, "kind": kind, "status": status, "doing": doing}
        self._send(CustomEvent(name="work_step", value={**step, "done": done}))

    def send_images(self, images: dict[str, str]) -> None:
        """Set characters' photos, all in one change.

        The run records which of the photos the model wants are missing.

        Args:
            images: The image URLs, by character id.
        """
        changes = []
        for character_id, url in images.items():
            self._graph.characters[character_id].image = url
            path = f"/characters/{character_id}/image"
            changes.append({"op": "add", "path": path, "value": url})
        if changes:
            self._send(StateDeltaEvent.model_validate({"delta": changes}))
        missing = [id_ for id_ in self.photo_ids if id_ not in images]
        if missing:
            self._record_skip(
                {"type": "add_photos", "ids": missing},
                "No photo was found under the title of the last find_plot call.",
            )

    def answer_held(self, approved: bool) -> None:
        """Apply the blocks the run held, in order.

        Args:
            approved: Whether to apply the removals too, or skip them.
        """
        answer = "human_approved" if approved else "human_denied"
        for held in self._run.list_events("block_held"):
            self._run.append_event("on_resume", answer, key=held.key)
            self._apply_block(held.data["block"])

    def drop_held(self) -> None:
        """Skip all the blocks the run held, because the user moved on."""
        for held in self._run.list_events("block_held"):
            self._record_skip(held.data["block"], "A human declined this.")

    def _apply_blocks(self, blocks: list[JsonObject]) -> None:
        """Apply the complete blocks that are not done yet, one event each.

        Args:
            blocks: Every complete block so far.
        """
        for raw in blocks[self._blocks_done :]:
            self._blocks_done += 1
            self._apply_block(raw)

    def _apply_block(self, raw: JsonObject) -> None:
        """Apply one complete block, hold it for the user, or skip it."""
        try:
            [block] = BlockAnswer.model_validate({"blocks": [raw]}).blocks
            if isinstance(block, MessageBlock) or self._hold_block(block):
                return
            if isinstance(block, AddPhotos):
                self._request_photos(block)
                return
            changes = apply_block(self._graph, block)
        except ValidationError:
            self._record_skip(raw, "It does not match the schema.")
        except BlockSkipped as skipped:
            self._record_skip(raw, str(skipped))
        else:
            if changes:
                self._send(StateDeltaEvent.model_validate({"delta": changes}))

    def _request_photos(self, block: AddPhotos) -> None:
        """Note whose photos to look up after the run.

        Unknown characters and those that have a photo are skipped.
        """
        for name_or_id in block.ids:
            try:
                character_id = get_character_id(self._graph, name_or_id)
                if self._graph.characters[character_id].image:
                    raise BlockSkipped(f"{name_or_id!r} already has a photo.")
                self.photo_ids.append(character_id)
            except BlockSkipped as skipped:
                self._record_skip(
                    {"type": block.type, "ids": [name_or_id]}, str(skipped)
                )

    def _hold_block(self, block: GraphBlock | AddPhotos) -> bool:
        """Hold a removal the user must approve, and every block after it.

        Args:
            block: The block. A removal of a character or a group is checked like
                a tool call.

        Returns:
            Whether the block is on hold.

        Raises:
            BlockSkipped: The item is unknown, or the removal was denied.
        """
        if not isinstance(block, RemoveCharacter | RemoveGroup):
            if self._is_holding:
                self._run.append_event("answer", "block_held", block=block.model_dump())
            return self._is_holding
        get_id = get_group_id if isinstance(block, RemoveGroup) else get_character_id
        block.id = get_id(self._graph, block.id)
        call = ToolCall(id=block.id, name=block.type, arguments={"id": block.id})
        decision = self._agent.middleware.consult_seam("before_tool", self._run, call)
        if isinstance(decision, Deny):
            raise BlockSkipped(decision.reason)
        if not isinstance(decision, Pause):
            return False
        self._is_holding = True
        self._run.append_event(
            "answer", "block_held", key=decision.key, block=block.model_dump()
        )
        return True

    def _apply_last_block(self) -> None:
        """Apply the block the stream ended on, unless it was cut off."""
        blocks = read_blocks(self._answer_json)
        try:
            from_json(self._answer_json)
        except ValueError:
            if blocks and blocks[-1].get("type") != "message":
                self._record_skip(blocks.pop(), "The answer was cut off.")
        self._apply_blocks(blocks)

    def _record_skip(self, block: JsonObject, reason: str) -> None:
        """Note on the run that a block was skipped, and why."""
        self._run.append_event("answer", "block_skipped", block=block, reason=reason)

    def _send_chunk(self, text: str, is_thought: bool) -> None:
        """Send text, in a new message if it switches to or from thoughts."""
        if is_thought != self._is_thought:
            self._close_message()
            self._open_message(is_thought)
        if is_thought:
            self._send(
                ReasoningMessageContentEvent(message_id=self._message_id, delta=text)
            )
        else:
            self._sent += text
            self._send(TextMessageContentEvent(message_id=self._message_id, delta=text))

    def _open_message(self, is_thought: bool) -> None:
        """Start a message of thoughts or of reply text."""
        self._is_thought = is_thought
        self._message_id = uuid.uuid4().hex
        if is_thought:
            self._send(ReasoningStartEvent(message_id=self._message_id))
            self._send(ReasoningMessageStartEvent(message_id=self._message_id))
        else:
            self._send(
                TextMessageStartEvent(message_id=self._message_id, role="assistant")
            )

    def _close_message(self) -> None:
        """End the open message, if any. Clients need this before the run ends."""
        if self._is_thought is None:
            return
        if self._is_thought:
            self._send(ReasoningMessageEndEvent(message_id=self._message_id))
            self._send(ReasoningEndEvent(message_id=self._message_id))
        else:
            self._send(TextMessageEndEvent(message_id=self._message_id))
        self._is_thought = None

    def _send_context_usage(self, usage: Usage) -> None:
        """Send how much of the context window the latest call used."""
        # The total also counts thinking, which the next call does not resend.
        used = usage.input_tokens + usage.output_tokens
        self._send(
            CustomEvent(
                name="context_usage",
                value={"used": used, "window": self._agent.llm.token_budget},
            )
        )

    def _send_tool_call(self, call: ToolCall) -> None:
        """Send a tool call, whole."""
        self._send(ToolCallStartEvent(tool_call_id=call.id, tool_call_name=call.name))
        self._send(
            ToolCallArgsEvent(tool_call_id=call.id, delta=json.dumps(call.arguments))
        )
        self._send(ToolCallEndEvent(tool_call_id=call.id))
