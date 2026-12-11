"""Tests that the character agent is composed and runs its loop."""

import pytest

from agent.providers import ChatResponse, GeminiProvider, Message, ToolCall
from agent.tool_registry import ToolSchema
from src.config import Settings
from src.main import build_agent
from tests.fakes import make_settings

MIDDLEWARE = ("StepBudget", "TieredApproval", "ToolResultSanitizer", "ContextBudget")


def test_build_agent_composes_tools_and_middleware() -> None:
    """Both tools and the four guards register; the input guard needs a decider."""
    agent = build_agent(make_settings())
    assert set(agent.tools.tools) == {"find_plot", "find_character_photos"}
    stack = agent.middleware.describe_stack()
    assert all(name in stack for name in MIDDLEWARE)
    assert "InputGuard" not in stack

    guarded = build_agent(make_settings(decider_url="https://decider.test"))
    assert "InputGuard" in guarded.middleware.describe_stack()


def test_run_loop_sends_tool_result_back(monkeypatch: pytest.MonkeyPatch) -> None:
    """The model's tool call runs, and its wrapped output reaches the next call."""
    arguments = {"title": "Dark", "kind": "series", "characters": ["Jonas"]}
    replies = [
        ChatResponse(
            tool_calls=[
                ToolCall(id="call-1", name="find_character_photos", arguments=arguments)
            ]
        ),
        ChatResponse(text="```mermaid\ngraph LR\n```"),
    ]
    sent: list[list[Message]] = []

    def send_chat(
        self: GeminiProvider,
        messages: list[Message],
        system: str | None = None,
        tools: list[ToolSchema] | None = None,
        text_format: object = None,
        model: str | None = None,
    ) -> ChatResponse:
        sent.append(messages)
        return replies.pop(0)

    def find_character_photos(title: str, kind: str, characters: list[str]) -> str:
        """Stand in for the real tool.

        Args:
            title: The title.
            kind: movie or series.
            characters: The names.
        """
        return f"photos of {characters} in {title}"

    monkeypatch.setattr(GeminiProvider, "send_chat", send_chat)
    settings = make_settings(
        gemini_api_key="test-key",
        llm_chain=[{"provider": "gemini", "model": "gemini-test"}],
    )
    agent = build_agent(settings)
    agent.tools.register_tool("find_character_photos", find_character_photos)

    answer = agent.run_loop("Who is in Dark?")

    assert answer == "```mermaid\ngraph LR\n```"
    tool_message = sent[1][-1]
    assert tool_message.role == "tool"
    assert tool_message.tool_result is not None
    assert tool_message.tool_result.call_id == "call-1"
    assert tool_message.text.startswith('<tool_result id="E1">')
    assert "photos of ['Jonas'] in Dark" in tool_message.text


@pytest.mark.live
def test_character_graph_live() -> None:
    """The real agent answers with a Mermaid graph and image URLs."""
    answer = build_agent(Settings()).run_loop(
        "Who are the main characters in Breaking Bad?"
    )
    assert "```mermaid" in answer
    assert "https://" in answer
