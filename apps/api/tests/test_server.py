"""Tests that the chat endpoint answers and keeps each conversation's session."""

import pytest
from fastapi.testclient import TestClient

from agent.agent import Agent
from agent.providers import AllModelsFailed
from agent.session import Session
from src.main import build_agent
from src.server import create_app
from tests.fakes import make_settings


def test_chat_reuses_session(monkeypatch: pytest.MonkeyPatch) -> None:
    """A reply carries a session id, and sending it back continues that session."""
    seen: list[str] = []

    def run_loop(self: Agent, question: str, *, session: Session) -> str:
        seen.append(session.id)
        return f"answer to {question}"

    monkeypatch.setattr(Agent, "run_loop", run_loop)
    client = TestClient(create_app(build_agent(make_settings())))

    first = client.post("/chat", json={"message": "Who is in Dark?"}).json()
    second = client.post(
        "/chat", json={"message": "And Jonas?", "session_id": first["session_id"]}
    ).json()

    assert first["reply"] == "answer to Who is in Dark?"
    assert second["session_id"] == first["session_id"]
    assert seen == [first["session_id"], first["session_id"]]


def test_chat_returns_503_when_no_model_answers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A chain with no working model is a 503, not a crash."""

    def run_loop(self: Agent, question: str, *, session: Session) -> str:
        raise AllModelsFailed([])

    monkeypatch.setattr(Agent, "run_loop", run_loop)
    client = TestClient(create_app(build_agent(make_settings())))

    response = client.post("/chat", json={"message": "Who is in Dark?"})

    assert response.status_code == 503
