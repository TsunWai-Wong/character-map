"""Tests that the server answers, streams runs and keeps each chat's session."""

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient

from agent.agent import Agent, Emit
from agent.event_store import RunState
from agent.models import Usage
from agent.providers import AllModelsFailed, ChatResponse, GeminiProvider, ToolCall
from agent.session import Session
from agent.tool_registry import ToolSchema
from src.config import Settings
from src.main import build_agent
from src.server import create_app
from tests.fakes import make_settings


def _make_client(settings: Settings) -> TestClient:
    """Serve the agent built from the settings."""
    return TestClient(create_app(build_agent(settings), settings.cors_origins))


def _run_input() -> dict[str, Any]:
    """Return the input of a run on one chat with one user message."""
    return {
        "threadId": "chat-1",
        "runId": "run-1",
        "messages": [{"id": "m1", "role": "user", "content": "Who is in Dark?"}],
    }


def _stream_run(client: TestClient) -> list[dict[str, Any]]:
    """Run the agent once and return the streamed events."""
    body = client.post("/agent", json=_run_input()).text
    return [
        json.loads(line.removeprefix("data: "))
        for line in body.splitlines()
        if line.startswith("data: ")
    ]


def test_chat_reuses_session(monkeypatch: pytest.MonkeyPatch) -> None:
    """A reply carries a session id, and sending it back continues that session."""
    seen: list[str] = []

    def run_loop(self: Agent, question: str, *, session: Session) -> str:
        seen.append(session.id)
        return f"answer to {question}"

    monkeypatch.setattr(Agent, "run_loop", run_loop)
    client = _make_client(make_settings())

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
    client = _make_client(make_settings())

    response = client.post("/chat", json={"message": "Who is in Dark?"})

    assert response.status_code == 503


def test_agent_streams_run_in_order(monkeypatch: pytest.MonkeyPatch) -> None:
    """A run with one tool call streams each step, the call, the answer and usage."""
    arguments = {"title": "Dark", "kind": "series"}
    replies = [
        ChatResponse(
            tool_calls=[ToolCall(id="call-1", name="find_plot", arguments=arguments)],
            usage=Usage(input_tokens=10, output_tokens=2, total_tokens=12),
        ),
        ChatResponse(
            text="Jonas and Martha.",
            usage=Usage(input_tokens=30, output_tokens=5, total_tokens=35),
        ),
    ]

    def send_chat(
        self: GeminiProvider,
        messages: object,
        system: str | None = None,
        tools: list[ToolSchema] | None = None,
        text_format: object = None,
        model: str | None = None,
    ) -> ChatResponse:
        return replies.pop(0)

    def find_plot(title: str, kind: str) -> str:
        """Stand in for the real tool.

        Args:
            title: The title.
            kind: movie or series.
        """
        return f"plot of {title}"

    monkeypatch.setattr(GeminiProvider, "send_chat", send_chat)
    settings = make_settings(
        gemini_api_key="test-key",
        llm_chain=[{"provider": "gemini", "model": "gemini-test"}],
    )
    agent = build_agent(settings)
    agent.tools.register_tool("find_plot", find_plot)
    client = TestClient(create_app(agent, settings.cors_origins))

    events = _stream_run(client)

    assert [event["type"] for event in events] == [
        "RUN_STARTED",
        "STEP_STARTED",
        "STEP_FINISHED",
        "TOOL_CALL_START",
        "TOOL_CALL_ARGS",
        "TOOL_CALL_END",
        "TOOL_CALL_RESULT",
        "STEP_STARTED",
        "STEP_FINISHED",
        "TEXT_MESSAGE_START",
        "TEXT_MESSAGE_CONTENT",
        "TEXT_MESSAGE_END",
        "RUN_FINISHED",
    ]
    assert events[0]["threadId"] == "chat-1"
    assert events[3]["toolCallName"] == "find_plot"
    assert json.loads(events[4]["delta"]) == arguments
    assert events[6]["toolCallId"] == "call-1"
    assert "plot of Dark" in events[6]["content"]
    assert events[10]["delta"] == "Jonas and Martha."
    assert events[-1]["usage"] == [
        {"inputTokens": 40, "outputTokens": 7, "totalTokens": 47}
    ]


def test_agent_ends_with_run_error_when_no_model_answers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A chain with no working model ends the stream with RUN_ERROR."""

    def run_loop(self: Agent, question: str, *, state: RunState, emit: Emit) -> str:
        raise AllModelsFailed([])

    monkeypatch.setattr(Agent, "run_loop", run_loop)

    events = _stream_run(_make_client(make_settings()))

    assert [event["type"] for event in events] == ["RUN_STARTED", "RUN_ERROR"]
    assert events[-1]["code"] == "all_models_failed"


def test_agent_refuses_second_run_in_running_chat(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A chat takes one run at a time, and is free again once its run ends."""
    during_run: list[int] = []

    def run_loop(self: Agent, question: str, *, state: RunState, emit: Emit) -> str:
        if not during_run:
            during_run.append(client.post("/agent", json=_run_input()).status_code)
        return "done"

    monkeypatch.setattr(Agent, "run_loop", run_loop)
    client = _make_client(make_settings())

    first = client.post("/agent", json=_run_input())
    after_run = client.post("/agent", json=_run_input())

    assert during_run == [409]
    assert first.status_code == 200
    assert after_run.status_code == 200
