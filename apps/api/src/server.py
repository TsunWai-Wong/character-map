"""Serve the character-graph agent over HTTP."""

import logging
import threading
import uuid
from collections.abc import Iterator
from queue import Queue

from ag_ui.core import (
    PROTOCOL_VERSION,
    BaseEvent,
    RunAgentInput,
    RunErrorEvent,
    RunFinishedEvent,
    RunStartedEvent,
    TextMessageContentEvent,
    TextMessageEndEvent,
    TextMessageStartEvent,
    TextPart,
    TokenUsage,
    UserMessage,
)
from ag_ui.encoder import EventEncoder
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from agent.agent import Agent, Emit
from agent.event_store import RunState
from agent.monitoring import setup_tracing
from agent.providers import AllModelsFailed
from agent.session import Session
from src.config import Settings
from src.main import build_agent

logger = logging.getLogger(__name__)


class ChatRequest(BaseModel):
    """A message from the chat panel. No session_id starts a new chat."""

    message: str
    session_id: str | None = None


class ChatReply(BaseModel):
    """The agent's answer, and the session to send the next message to."""

    session_id: str
    reply: str


def create_app(agent: Agent, cors_origins: list[str]) -> FastAPI:
    """Build the app around an agent.

    Sessions live in memory, so they end when the server stops.

    Args:
        agent: The agent that answers each message.
        cors_origins: Web app origins that may call the API from a browser.

    Returns:
        The app.
    """
    app = FastAPI()
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_methods=["POST"],
        allow_headers=["*"],
    )
    sessions: dict[str, Session] = {}
    running_chats: set[str] = set()
    lock = threading.Lock()

    @app.post("/chat")
    def answer_message(request: ChatRequest) -> ChatReply:
        """Answer one message, in its session if it has one."""
        session = sessions.get(request.session_id or "") or Session.begin_session()
        sessions[session.id] = session
        try:
            reply = agent.run_loop(request.message, session=session)
        except AllModelsFailed as error:
            raise HTTPException(status_code=503, detail=str(error)) from error
        return ChatReply(session_id=session.id, reply=reply)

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
            session = sessions.setdefault(run.thread_id, Session(id=run.thread_id))

        events: Queue[BaseEvent | None] = Queue()

        def drive_run() -> None:
            """Run to the end, even if the client stops listening."""
            try:
                _stream_run(agent, session, run, question, events.put)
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


def _stream_run(
    agent: Agent, session: Session, run: RunAgentInput, question: str, emit: Emit
) -> None:
    """Run the agent and emit the run, ending with RUN_FINISHED or RUN_ERROR.

    Args:
        agent: The agent.
        session: The chat's session.
        run: The run's input.
        question: The user's message.
        emit: Receives each event.
    """
    emit(
        RunStartedEvent(
            thread_id=run.thread_id,
            run_id=run.run_id,
            protocol_version=PROTOCOL_VERSION,
        )
    )
    try:
        state = session.begin_run(question)
        answer = agent.run_loop(question, state=state, emit=emit)
    except AllModelsFailed as error:
        emit(RunErrorEvent(message=str(error), code="all_models_failed"))
        return
    except Exception:
        logger.exception("Run %s in chat %s failed", run.run_id, run.thread_id)
        emit(RunErrorEvent(message="The agent failed. Try again."))
        return

    message_id = uuid.uuid4().hex
    emit(TextMessageStartEvent(message_id=message_id, role="assistant"))
    emit(TextMessageContentEvent(message_id=message_id, delta=answer))
    emit(TextMessageEndEvent(message_id=message_id))
    emit(
        RunFinishedEvent(
            thread_id=run.thread_id, run_id=run.run_id, usage=[_count_tokens(state)]
        )
    )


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
    return create_app(build_agent(settings), settings.cors_origins)
