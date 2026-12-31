"""Serve the character-graph agent over HTTP."""

import asyncio
import logging
import threading
import time
from collections.abc import AsyncIterator, Callable, Iterator, Mapping
from contextlib import asynccontextmanager
from pathlib import PurePosixPath
from queue import Queue
from urllib.parse import unquote

from ag_ui.core import (
    PROTOCOL_VERSION,
    AssistantMessage,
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
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from agent.agent import Agent
from agent.event_store import AGENT_MESSAGE, INJECTED_MESSAGE, RunState
from agent.llm_service import LLMService
from agent.monitoring import setup_tracing
from agent.prompts import PromptRegistry
from agent.providers import (
    AllModelsFailed,
    ChatGPTLogin,
    ErrorClass,
    ReplyBroken,
    SignedOut,
    classify_error,
)
from agent.session import Session
from gen_ui.graph import Character, Edit, GraphState, Group, describe_edits
from gen_ui.stream import UiStream
from src.config import NonBlankStr, Settings
from src.daily_limits import DailyLimits
from src.login_routes import build_login_routes
from src.main import build_agent
from src.services import build_services
from src.services.characters import CharacterService
from src.services.document_store import DOCUMENT_ATTACHED, DocumentMeta
from src.services.document_text import DocumentError, check_size, extract_text
from src.user_cookie import make_user, read_user

logger = logging.getLogger(__name__)


class ChatTitle(BaseModel):
    """The title the model gives a chat."""

    title: NonBlankStr


def create_app(agent: Agent, settings: Settings) -> FastAPI:
    """Build the app around an agent.

    Sessions live in memory, so they end when the server stops or the chat is
    idle too long.

    Args:
        agent: The agent that answers each message.
        settings: Application settings.

    Returns:
        The app.
    """
    services = build_services(settings)
    photos, documents = services.characters, services.documents
    secret = settings.cookie_secret.get_secret_value()
    idle_seconds = settings.session_idle_minutes * 60
    sessions: dict[tuple[str, str], Session] = {}
    running_chats: set[tuple[str, str]] = set()
    limits = DailyLimits(
        settings.daily_model_calls_per_user,
        settings.daily_model_calls_per_ip,
        settings.daily_model_calls_total,
    )
    # Only the upload route uses it, on the event loop's one thread.
    upload_limits = DailyLimits(
        settings.daily_upload_bytes_per_user,
        settings.daily_upload_bytes_per_ip,
        settings.daily_upload_bytes_total,
    )
    lock = threading.Lock()

    def delete_idle() -> None:
        """Forget the idle chats, and delete the old documents of gone chats."""
        with lock:
            _drop_idle(sessions, running_chats, idle_seconds)
            documents.delete_old(set(sessions), time.time() - idle_seconds)

    async def clean_up() -> None:
        """Delete what is idle, at the start and then at each interval."""
        while True:
            try:
                await asyncio.to_thread(delete_idle)
            except OSError:
                logger.exception("Could not delete old documents.")
            await asyncio.sleep(settings.cleanup_interval_seconds)

    @asynccontextmanager
    async def run_cleanup(app: FastAPI) -> AsyncIterator[None]:
        """Clean up for as long as the app runs."""
        task = asyncio.create_task(clean_up())
        yield
        task.cancel()

    app = FastAPI(lifespan=run_cleanup)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["POST", "DELETE"],
        allow_headers=["*"],
    )
    keys = {"gemini": settings.gemini_api_key, "openai": settings.openai_api_key}
    providers = {choice.provider for choice in agent.llm.chain}
    # A model with a key can answer without the login.
    needs_login = "openai" in providers and not any(map(keys.get, providers))
    is_plan_first = (
        agent.llm.chain[0].provider == "openai" and not settings.openai_api_key
    )
    app.include_router(
        build_login_routes(
            ChatGPTLogin(settings), needs_login, needs_login or is_plan_first
        )
    )

    def read_file(name: str, data: bytes) -> list[str]:
        """Extract a file's paragraphs, and refuse it if it is too long.

        Near the limit, Gemini counts the tokens, so it runs off the event loop.
        """
        lines = extract_text(name, data, settings)
        check_size(lines, settings, agent.llm.count_tokens)
        return lines

    @app.post("/documents")
    async def upload_document(thread_id: str, request: Request) -> JSONResponse:
        """Save a file attached to a chat, and return its id and size.

        The body is the file, and the X-File-Name header its URL-encoded name.
        """
        user_id = read_user(request.cookies.get("user"), secret)
        cookie = None
        if user_id is None:
            user_id, cookie = make_user(secret)
        ip = request.client.host if request.client else ""
        if upload_limits.is_over(user_id, ip):
            raise HTTPException(429, "Too many uploads today. Try again tomorrow.")
        name = unquote(request.headers.get("x-file-name", "")).strip()
        if not name:
            raise HTTPException(422, "The file has no name.")
        types = settings.document_types
        if PurePosixPath(name).suffix.lower() not in types:
            raise HTTPException(415, f"You can only add {', '.join(types)} files.")

        max_bytes = settings.document_max_bytes
        too_big = HTTPException(413, f"The file is over {max_bytes // 1_000_000} MB.")
        if int(request.headers.get("content-length", 0)) > max_bytes:
            raise too_big
        body = bytearray()
        async for chunk in request.stream():
            body += chunk
            if len(body) > max_bytes:
                raise too_big
        data = bytes(body)
        upload_limits.add_use(user_id, ip, len(data))

        try:
            lines = await asyncio.to_thread(read_file, name, data)
        except DocumentError as error:
            raise HTTPException(422, str(error)) from error
        meta = await asyncio.to_thread(
            documents.save_document, user_id, thread_id, name, data, lines
        )
        response = JSONResponse(
            meta.model_dump(include={"id", "name", "lines", "words"})
        )
        _set_cookie(response, cookie, settings)
        return response

    @app.delete("/documents/{document_id}", status_code=204)
    def delete_document(document_id: str, request: Request) -> None:
        """Delete a document the user removed from the message box."""
        user_id = read_user(request.cookies.get("user"), secret)
        if user_id:
            with lock:
                documents.delete_document(user_id, document_id)

    @app.post("/agent")
    def run_agent(run: RunAgentInput, request: Request) -> StreamingResponse:
        """Run the agent on the chat's last user message, streamed as AG-UI events.

        The user cookie and the thread id pick the session. One run per chat at
        a time.
        """
        user_id = read_user(request.cookies.get("user"), secret)
        cookie = None
        if user_id is None:
            user_id, cookie = make_user(secret)
        ip = request.client.host if request.client else ""
        chat = (user_id, run.thread_id)
        question = _read_question(run)
        if not question:
            raise HTTPException(status_code=422, detail="No user message to answer.")
        attached: list[DocumentMeta] = []
        events: Queue[BaseEvent | None] = Queue()
        with lock:
            # In the lock, so the cleanup can't delete a document being sent.
            for document_id in (run.forwarded_props or {}).get("documents", []):
                meta = documents.load_meta(user_id, str(document_id))
                if meta is None or meta.thread_id != run.thread_id:
                    raise HTTPException(status_code=404, detail="Document not found.")
                attached.append(meta)
            _drop_idle(sessions, running_chats, idle_seconds)
            if chat in running_chats:
                raise HTTPException(
                    status_code=409, detail="This chat already has a run going."
                )
            if limits.is_over(user_id, ip):
                events.put(
                    RunStartedEvent(
                        thread_id=run.thread_id,
                        run_id=run.run_id,
                        protocol_version=PROTOCOL_VERSION,
                    )
                )
                events.put(
                    RunErrorEvent(
                        message="The app is busy. Try again later.", code="busy"
                    )
                )
                events.put(None)
                return _send_events(events, cookie, settings)
            running_chats.add(chat)
            is_new = chat not in sessions
            session = sessions.setdefault(
                chat, Session(id=run.thread_id, user_id=user_id)
            )

        # Only the server writes answers, so one here means it forgot the chat.
        expired = is_new and any(isinstance(m, AssistantMessage) for m in run.messages)
        calls_before = session.event_store.count_events("model_call")
        naming = (
            threading.Thread(
                target=_name_chat,
                args=(agent.llm, session, question, settings, events.put),
                daemon=True,
            )
            if is_new and not expired
            else None
        )

        def drive_run() -> None:
            """Run to the end, even if the client stops listening."""
            try:
                _stream_run(
                    agent,
                    photos,
                    session,
                    run,
                    question,
                    attached,
                    expired,
                    events.put,
                    naming,
                )
            finally:
                calls = session.event_store.count_events("model_call") - calls_before
                if naming:
                    # The title call is not on the log.
                    calls += 1
                with lock:
                    running_chats.discard(chat)
                    limits.add_use(user_id, ip, calls)
                events.put(None)

        threading.Thread(target=drive_run, daemon=True).start()
        return _send_events(events, cookie, settings)

    if settings.web_dir:
        # Stops a website from pointing its own name at the Mac app.
        app.add_middleware(
            TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"]
        )
        # Last, because it answers every path that is left.
        app.mount("/", StaticFiles(directory=settings.web_dir, html=True))
    return app


def _drop_idle(
    sessions: dict[tuple[str, str], Session],
    running_chats: set[tuple[str, str]],
    idle_seconds: float,
) -> None:
    """Forget the chats with no activity for longer than idle_seconds.

    A chat with a run going is skipped, as its log may be changing.

    Args:
        sessions: The sessions, by user id and thread id.
        running_chats: The chats with a run going.
        idle_seconds: How long a chat may stay idle.
    """
    oldest = time.time() - idle_seconds
    idle = [
        chat
        for chat, session in sessions.items()
        if chat not in running_chats and session.updated_at < oldest
    ]
    for chat in idle:
        del sessions[chat]


def _send_events(
    events: Queue[BaseEvent | None], cookie: str | None, settings: Settings
) -> StreamingResponse:
    """Stream the events, and set the user cookie if it is new.

    Args:
        events: The run's events. None marks the end.
        cookie: The new user's cookie value, or None to keep the one sent.
        settings: Application settings.

    Returns:
        The response.
    """
    encoder = EventEncoder()
    response = StreamingResponse(
        _encode_events(events, encoder), media_type=encoder.get_content_type()
    )
    _set_cookie(response, cookie, settings)
    return response


def _set_cookie(response: Response, cookie: str | None, settings: Settings) -> None:
    """Set the user cookie on a response, if the user is new.

    Args:
        response: The response.
        cookie: The new user's cookie value, or None to keep the one sent.
        settings: Application settings.
    """
    if cookie:
        response.set_cookie(
            "user",
            cookie,
            max_age=settings.cookie_max_age_seconds,
            secure=settings.cookie_secure,
            httponly=True,
            samesite="lax",
        )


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
    attached: list[DocumentMeta],
    expired: bool,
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
        attached: The documents attached to the message.
        expired: The server forgot the chat's earlier messages.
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
    if expired:
        emit(CustomEvent(name="chat_expired", value=True))
    if naming:
        naming.start()

    end: BaseEvent
    try:
        graph = GraphState.model_validate(run.state or {})
        if _answer_interrupts(agent, photos, session, run, graph, emit):
            end = RunFinishedEvent(thread_id=run.thread_id, run_id=run.run_id)
        else:
            state = _ask_agent(
                agent, photos, session, run, question, attached, graph, emit
            )
            end = RunFinishedEvent(
                thread_id=run.thread_id,
                run_id=run.run_id,
                usage=[_count_tokens(state)],
                outcome=_build_interrupt(state, graph),
            )
    except AllModelsFailed as error:
        logger.warning("Run %s in chat %s failed: %s", run.run_id, run.thread_id, error)
        errors = [e for _, e in error.failures]
        classes = {classify_error(e) for e in errors}
        signed_out = [e for e in errors if isinstance(e, SignedOut)]
        if ErrorClass.RATE_LIMITED in classes:
            end = RunErrorEvent(
                message="The model has reached its usage limit. Try again in a "
                "minute, or tomorrow if this keeps happening.",
                code="rate_limited",
            )
        # Signing in only helps if no other model was there to answer.
        elif signed_out and classes == {ErrorClass.UNAVAILABLE}:
            end = RunErrorEvent(message=str(signed_out[0]), code="all_models_failed")
        else:
            end = RunErrorEvent(
                message="The model is overloaded or timed out. Try again in a minute.",
                code="all_models_failed",
            )
    except ReplyBroken:
        logger.exception("Run %s in chat %s broke", run.run_id, run.thread_id)
        end = RunErrorEvent(
            message="The model stopped partway through its answer. Undo its "
            "changes, or send your message again.",
            code="reply_broken",
        )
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
    attached: list[DocumentMeta],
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
        attached: The documents attached to the message.
        graph: The graph on the board.
        emit: Receives each event.

    Returns:
        The finished run.
    """
    note = _write_note(session, run, graph, attached)
    state = session.begin_run(question)
    for meta in attached:
        # The document tools find the chat's documents on its log.
        state.append_event(
            "run",
            DOCUMENT_ATTACHED,
            key=meta.id,
            name=meta.name,
            user_id=session.user_id,
        )
    state.shared_state = graph
    known = set(graph.characters)
    if note:
        state.record_message(INJECTED_MESSAGE, agent.llm.build_user_message(note))
    stream = UiStream(emit, agent, state, graph)
    state.send_step = stream.send_step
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


def _write_note(
    session: Session,
    run: RunAgentInput,
    graph: GraphState,
    attached: list[DocumentMeta],
) -> str:
    """Tell the model what the graph alone does not show.

    That is what the panel adds as context, such as the selected cards, each
    edit since the last message, the last answer's blocks that were skipped,
    and the documents attached to the message.

    Args:
        session: The chat's session, before this run begins.
        run: The run's input. The panel sends the edits in its forwarded props.
        graph: The graph on the board now.
        attached: The documents attached to the message.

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
    notes = ["\n".join(["[Board update]", *parts])] if parts else []
    if attached:
        files = "".join(f"\n- {meta.describe()}" for meta in attached)
        notes.append(f"[Attached]{files}")
    return "\n\n".join(notes)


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
