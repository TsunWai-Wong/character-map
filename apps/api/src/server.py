"""Serve the character-graph agent over HTTP."""

import logging
import threading
from collections.abc import Callable, Iterator, Mapping
from queue import Queue

from ag_ui.core import (
    PROTOCOL_VERSION,
    BaseEvent,
    CustomEvent,
    Interrupt,
    RunAgentInput,
    RunErrorEvent,
    RunFinishedEvent,
    RunFinishedInterruptOutcome,
    RunStartedEvent,
    TextPart,
    TokenUsage,
    UserMessage,
)
from ag_ui.encoder import EventEncoder
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from agent.agent import Agent
from agent.event_store import AGENT_MESSAGE, INJECTED_MESSAGE, RunState
from agent.llm_service import LLMService
from agent.monitoring import setup_tracing
from agent.prompts import PromptRegistry
from agent.providers import AllModelsFailed
from agent.session import Session
from gen_ui.graph import Character, Edit, GraphState, Group, describe_edits
from gen_ui.stream import UiStream
from src.config import NonBlankStr, Settings
from src.main import build_agent
from src.services import build_services
from src.services.characters import CharacterService

logger = logging.getLogger(__name__)


class ChatTitle(BaseModel):
    """The title the model gives a chat."""

    title: NonBlankStr


def create_app(agent: Agent, settings: Settings) -> FastAPI:
    """Build the app around an agent.

    Sessions live in memory, so they end when the server stops.

    Args:
        agent: The agent that answers each message.
        settings: Application settings.

    Returns:
        The app.
    """
    app = FastAPI()
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["POST"],
        allow_headers=["*"],
    )
    photos = build_services(settings).characters
    sessions: dict[str, Session] = {}
    running_chats: set[str] = set()
    lock = threading.Lock()

    @app.post("/agent")
    def run_agent(run: RunAgentInput) -> StreamingResponse:
        """Run the agent on the chat's last user message, streamed as AG-UI events.

        The thread id is the session id. One run per chat at a time.
        """
        question = _read_question(run)
        if not question:
            raise HTTPException(status_code=422, detail="No user message to answer.")
        with lock:
            if run.thread_id in running_chats:
                raise HTTPException(
                    status_code=409, detail="This chat already has a run going."
                )
            running_chats.add(run.thread_id)
            is_new = run.thread_id not in sessions
            session = sessions.setdefault(run.thread_id, Session(id=run.thread_id))

        events: Queue[BaseEvent | None] = Queue()
        naming = (
            threading.Thread(
                target=_name_chat,
                args=(agent.llm, session, question, settings, events.put),
                daemon=True,
            )
            if is_new
            else None
        )

        def drive_run() -> None:
            """Run to the end, even if the client stops listening."""
            try:
                _stream_run(agent, photos, session, run, question, events.put, naming)
            finally:
                with lock:
                    running_chats.discard(run.thread_id)
                events.put(None)

        threading.Thread(target=drive_run, daemon=True).start()
        encoder = EventEncoder()
        return StreamingResponse(
            _encode_events(events, encoder), media_type=encoder.get_content_type()
        )

    return app


def _read_question(run: RunAgentInput) -> str:
    """Return the text of the run's last user message.

    The session keeps the history, so earlier messages are not read.

    Args:
        run: The run's input.

    Returns:
        The text, or an empty string when there is none.
    """
    users = [message for message in run.messages if isinstance(message, UserMessage)]
    if not users:
        return ""
    content = users[-1].content
    if isinstance(content, str):
        return content.strip()
    return " ".join(p.text for p in content if isinstance(p, TextPart)).strip()


def _name_chat(
    llm: LLMService,
    session: Session,
    question: str,
    settings: Settings,
    emit: Callable[[BaseEvent], None],
) -> None:
    """Title a chat from its first prompt. If that fails, it stays untitled.

    Args:
        llm: The model service.
        session: The chat's session, which keeps the title.
        question: The chat's first prompt.
        settings: Application settings.
        emit: Receives the title.
    """
    max_chars = settings.chat_title_max_chars
    try:
        response = llm.generate_response(
            PromptRegistry(settings.prompts_dir).get_prompt(
                "chat_title", max_chars=str(max_chars)
            ),
            question,
            ChatTitle,
            model=None,
            timeout=settings.chat_title_timeout_seconds,
        )
    except Exception:
        logger.warning("Chat %s got no title", session.id, exc_info=True)
        return
    session.title = response.output.title[:max_chars].rstrip()
    emit(CustomEvent(name="chat_title", value=session.title))


def _stream_run(
    agent: Agent,
    photos: CharacterService,
    session: Session,
    run: RunAgentInput,
    question: str,
    emit: Callable[[BaseEvent], None],
    naming: threading.Thread | None,
) -> None:
    """Run the agent and emit the run, ending with RUN_FINISHED or RUN_ERROR.

    Args:
        agent: The agent.
        photos: Finds the photos of the characters the agent adds.
        session: The chat's session.
        run: The run's input.
        question: The user's message.
        emit: Receives each event.
        naming: Titles the chat alongside the run. None keeps its title.
    """
    emit(
        RunStartedEvent(
            thread_id=run.thread_id,
            run_id=run.run_id,
            protocol_version=PROTOCOL_VERSION,
        )
    )
    if naming:
        naming.start()

    end: BaseEvent
    try:
        graph = GraphState.model_validate(run.state or {})
        if _answer_interrupts(agent, photos, session, run, graph, emit):
            end = RunFinishedEvent(thread_id=run.thread_id, run_id=run.run_id)
        else:
            state = _ask_agent(agent, photos, session, run, question, graph, emit)
            end = RunFinishedEvent(
                thread_id=run.thread_id,
                run_id=run.run_id,
                usage=[_count_tokens(state)],
                outcome=_build_interrupt(state, graph),
            )
    except AllModelsFailed as error:
        end = RunErrorEvent(message=str(error), code="all_models_failed")
    except Exception:
        logger.exception("Run %s in chat %s failed", run.run_id, run.thread_id)
        end = RunErrorEvent(message="The agent failed. Try again.")

    # Clients reject any event after the run's last one.
    if naming:
        naming.join()
    emit(end)


def _answer_interrupts(
    agent: Agent,
    photos: CharacterService,
    session: Session,
    run: RunAgentInput,
    graph: GraphState,
    emit: Callable[[BaseEvent], None],
) -> bool:
    """Apply the blocks on hold since an earlier run asked about its removals.

    A no skips only the removals. A new message cancels the question, which
    skips every block.

    Args:
        agent: The agent.
        photos: Finds the photos of the characters that were on hold.
        session: The chat's session. Its log has the blocks on hold.
        run: The run's input. Each interrupt's id is the run that asked.
        graph: The graph on the board now.
        emit: Receives each change.

    Returns:
        Whether the user answered. Such a run makes no model call.

    Raises:
        LookupError: The removals are gone, because the server restarted.
    """
    answers = run.resume or []
    for answer in answers:
        asked = RunState(answer.interrupt_id, task="", event_store=session.event_store)
        stream = UiStream(emit, agent, asked, graph)
        if answer.status == "cancelled":
            stream.drop_held()
            continue
        if not asked.has_event("block_held"):
            raise LookupError(f"Run {asked.run_id} holds no removals.")
        known = set(graph.characters)
        stream.answer_held(answer.payload is True)
        _add_photos(photos, asked, graph, known, stream)
    return any(answer.status == "resolved" for answer in answers)


def _ask_agent(
    agent: Agent,
    photos: CharacterService,
    session: Session,
    run: RunAgentInput,
    question: str,
    graph: GraphState,
    emit: Callable[[BaseEvent], None],
) -> RunState:
    """Let the agent answer the user's message and edit the graph.

    Args:
        agent: The agent.
        photos: Finds the photos of the characters the agent adds.
        session: The chat's session.
        run: The run's input.
        question: The user's message.
        graph: The graph on the board.
        emit: Receives each event.

    Returns:
        The finished run.
    """
    note = _write_note(session, run, graph)
    state = session.begin_run(question)
    state.shared_state = graph
    known = set(graph.characters)
    if note:
        state.record_message(INJECTED_MESSAGE, agent.llm.build_user_message(note))
    stream = UiStream(emit, agent, state, graph)
    answer = agent.run_loop(question, state=state, emit=stream.send_event)
    stream.send_answer(answer)
    _add_photos(photos, state, graph, known, stream)
    return state


def _build_interrupt(
    state: RunState, graph: GraphState
) -> RunFinishedInterruptOutcome | None:
    """Ask the user about the characters and groups a run wants to remove.

    Args:
        state: The finished run.
        graph: The graph after the run.

    Returns:
        One interrupt that names them all. None if nothing is on hold.
    """
    blocks = [event.data["block"] for event in state.list_events("block_held")]
    items: dict[str, Mapping[str, Character | Group]] = {
        "remove_character": graph.characters,
        "remove_group": graph.groups,
    }
    held = dict.fromkeys((b["type"], b["id"]) for b in blocks if b["type"] in items)
    if not held:
        return None
    removals = [
        {
            "kind": block_type.removeprefix("remove_"),
            "name": items[block_type][id_].name or "unnamed",
        }
        for block_type, id_ in held
    ]
    return RunFinishedInterruptOutcome(
        interrupts=[
            Interrupt(id=state.run_id, reason="remove", metadata={"removals": removals})
        ]
    )


def _write_note(session: Session, run: RunAgentInput, graph: GraphState) -> str:
    """Tell the model what the graph alone does not show.

    That is what the panel adds as context, such as the selected cards, each
    edit since the last message, and the last answer's blocks that were skipped.

    Args:
        session: The chat's session, before this run begins.
        run: The run's input. The panel sends the edits in its forwarded props.
        graph: The graph on the board now.

    Returns:
        The note, or an empty string when there is nothing to tell.
    """
    parts = [f"{item.description}: {item.value}" for item in run.context or []]
    props = run.forwarded_props or {}
    edits = [Edit.model_validate(edit) for edit in props.get("edits", [])]
    store = session.event_store
    last_run = store.get_last_event("run_started")
    failed = [
        f"{event.data['block']}: {event.data['reason']}"
        for event in store.list_events("block_skipped")
        if last_run and event.run_id == last_run.run_id
    ]
    for heading, lines in (
        ("Edits since the last message, oldest first", describe_edits(edits, graph)),
        ("Changes you tried to make in your last answer, but that failed", failed),
    ):
        if lines:
            parts.append("\n- ".join([f"{heading}:", *lines]))
    return "\n".join(["[Board update]", *parts]) if parts else ""


def _add_photos(
    photos: CharacterService,
    state: RunState,
    graph: GraphState,
    known: set[str],
    stream: UiStream,
) -> None:
    """Give photos to the characters a run added or asked photos for.

    The title is the one whose plot the chat read last. Without one, there is
    nowhere to look.

    Args:
        photos: The photo lookup.
        state: The run. Its log has every tool call of the chat.
        graph: The graph after the run.
        known: The ids of the characters that were there before.
        stream: Has the ids the model asked photos for, and sends the photos.
    """
    names = {
        id_: character.name
        for id_, character in graph.characters.items()
        if id_ not in known or id_ in stream.photo_ids
    }
    plots = [
        call["arguments"]
        for event in state.event_store.list_events(AGENT_MESSAGE)
        for call in (event.payload or {})["tool_calls"]
        if call["name"] == "find_plot"
    ]
    if not names or not plots:
        # Still records that the photos the model asked for are missing.
        stream.send_images({})
        return
    plot = plots[-1]
    doing = "Looking for photos"
    stream.send_step("photos", doing)
    found = photos.find_photos(
        plot["title"],
        plot["kind"],
        list(dict.fromkeys(names.values())),
        plot.get("fandom_wiki"),
    )
    images = {id_: found[name] for id_, name in names.items() if name in found}
    stream.send_images(images)
    added = f"Added {len(images)} of {len(names)} photos"
    stream.send_step("photos", doing, added if images else "No photos found")


def _count_tokens(state: RunState) -> TokenUsage:
    """Total the tokens of a run's model calls.

    Args:
        state: The finished run.

    Returns:
        The run's input, output and total tokens.
    """
    store, run_id = state.event_store, state.run_id
    return TokenUsage(
        input_tokens=store.sum_field("model_call", "input_tokens", run_id),
        output_tokens=store.sum_field("model_call", "output_tokens", run_id),
        total_tokens=store.sum_field("model_call", "tokens", run_id),
    )


def _encode_events(
    events: Queue[BaseEvent | None], encoder: EventEncoder
) -> Iterator[str]:
    """Yield each event as SSE until the run ends.

    Args:
        events: The run's events. None marks the end.
        encoder: The SSE encoder.

    Yields:
        One encoded event at a time.
    """
    while (event := events.get()) is not None:
        yield encoder.encode(event)


def build_app() -> FastAPI:
    """Build the app from the settings, for `uvicorn --factory`."""
    settings = Settings()
    setup_tracing(settings)
    return create_app(build_agent(settings), settings)
