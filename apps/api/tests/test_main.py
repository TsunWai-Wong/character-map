"""Tests that the character agent is composed and runs its loop."""

import sys

import pytest

from agent.providers import ChatResponse, Message, ToolCall
from src.main import build_agent, main
from tests.fakes import make_settings, script_model

MIDDLEWARE = (
    "StepBudget",
    "TieredApproval",
    "ToolResultSanitizer",
    "ContextBudget",
    "DocumentReader",
)


def test_build_agent_composes_tools_and_middleware() -> None:
    """The tools, the four guards and the reader register; the input guard needs
    a decider, and the reader comes after it."""
    agent = build_agent(make_settings())
    assert set(agent.tools.tools) == {"find_plot", "read_document", "search_document"}
    stack = agent.middleware.describe_stack()
    assert all(name in stack for name in MIDDLEWARE)
    assert "InputGuard" not in stack

    guarded = build_agent(make_settings(decider_url="https://decider.test"))
    stack = guarded.middleware.describe_stack()
    assert stack.index("InputGuard") < stack.index("DocumentReader")


def test_run_loop_sends_tool_result_back(monkeypatch: pytest.MonkeyPatch) -> None:
    """The model's tool call runs, and its wrapped output reaches the next call."""
    arguments = {"title": "Dark", "kind": "series"}
    replies = [
        ChatResponse(
            tool_calls=[ToolCall(id="call-1", name="find_plot", arguments=arguments)]
        ),
        ChatResponse(text="Jonas and Martha."),
    ]
    sent: list[list[Message]] = []

    def reply(messages: list[Message]) -> ChatResponse:
        sent.append(messages)
        return replies.pop(0)

    def find_plot(title: str, kind: str) -> str:
        """Stand in for the real tool.

        Args:
            title: The title.
            kind: movie or series.
        """
        return f"plot of {title}"

    script_model(monkeypatch, reply)
    settings = make_settings(
        gemini_api_key="test-key",
        llm_chain=[{"provider": "gemini", "model": "gemini-test"}],
    )
    agent = build_agent(settings)
    agent.tools.register_tool("find_plot", find_plot)

    answer = agent.run_loop("Who is in Dark?")

    assert answer == "Jonas and Martha."
    tool_message = sent[1][-1]
    assert tool_message.role == "tool"
    assert tool_message.tool_result is not None
    assert tool_message.tool_result.call_id == "call-1"
    assert tool_message.text.startswith('<tool_result id="E1">')
    assert "plot of Dark" in tool_message.text


@pytest.mark.live
def test_character_graph_live(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The CLI prints the graph the real agent made."""
    monkeypatch.setattr(sys, "argv", ["main", "Map the characters of Breaking Bad"])
    main()
    assert (
        "Walter White" in capsys.readouterr().out.split("Characters in the graph:")[1]
    )
