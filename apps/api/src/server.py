"""Serve the character-graph agent over HTTP."""

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from agent.agent import Agent
from agent.monitoring import setup_tracing
from agent.providers import AllModelsFailed
from agent.session import Session
from src.config import Settings
from src.main import build_agent


class ChatRequest(BaseModel):
    """A message from the chat panel. No session_id starts a new chat."""

    message: str
    session_id: str | None = None


class ChatReply(BaseModel):
    """The agent's answer, and the session to send the next message to."""

    session_id: str
    reply: str


def create_app(agent: Agent) -> FastAPI:
    """Build the app around an agent.

    Sessions live in memory, so they end when the server stops.

    Args:
        agent: The agent that answers each message.

    Returns:
        The app.
    """
    app = FastAPI()
    sessions: dict[str, Session] = {}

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

    return app


def build_app() -> FastAPI:
    """Build the app from the settings, for `uvicorn --factory`."""
    settings = Settings()
    setup_tracing(settings)
    return create_app(build_agent(settings))
