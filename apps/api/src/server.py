"""Serve the character-graph agent over HTTP."""

import logging
import threading
import uuid
from collections.abc import Iterator
from queue import Queue

from ag_ui.core import (
    PROTOCOL_VERSION,
    BaseEvent,
    CustomEvent,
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
from agent.llm_service import LLMService
from agent.monitoring import setup_tracing
from agent.prompts import PromptRegistry
from agent.providers import AllModelsFailed
from agent.session import Session
from src.config import NonBlankStr, Settings
from src.main import build_agent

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
                _stream_run(agent, session, run, question, events.put, naming)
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
    llm: LLMService, session: Session, question: str, settings: Settings, emit: Emit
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
    session: Session,
    run: RunAgentInput,
    question: str,
    emit: Emit,
    naming: threading.Thread | None,
) -> None:
    """Run the agent and emit the run, ending with RUN_FINISHED or RUN_ERROR.

    Args:
        agent: The agent.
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
        state = session.begin_run(question)
        answer = agent.run_loop(question, state=state, emit=emit)
    except AllModelsFailed as error:
        end = RunErrorEvent(message=str(error), code="all_models_failed")
    except Exception:
        logger.exception("Run %s in chat %s failed", run.run_id, run.thread_id)
        end = RunErrorEvent(message="The agent failed. Try again.")
    else:
        message_id = uuid.uuid4().hex
        emit(TextMessageStartEvent(message_id=message_id, role="assistant"))
        emit(TextMessageContentEvent(message_id=message_id, delta=answer))
        emit(TextMessageEndEvent(message_id=message_id))
        end = RunFinishedEvent(
            thread_id=run.thread_id, run_id=run.run_id, usage=[_count_tokens(state)]
        )

    # Clients reject any event after the run's last one.
    if naming:
        naming.join()
    emit(end)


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
