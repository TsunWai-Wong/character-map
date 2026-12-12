"""Helpers shared by the tests."""

from collections.abc import Callable, Iterator
from typing import Any

import pytest

from agent.providers import ChatChunk, ChatResponse, GeminiProvider, Message
from src.config import Settings


def script_model(
    monkeypatch: pytest.MonkeyPatch, reply: Callable[[list[Message]], ChatResponse]
) -> None:
    """Make Gemini answer with reply, whether or not the call streams.

    Args:
        monkeypatch: Patches the provider.
        reply: Returns the response to the messages it is given.
    """

    def send_chat(
        self: GeminiProvider, messages: list[Message], *args: object, **kwargs: object
    ) -> ChatResponse:
        return reply(messages)

    def stream_chat(
        self: GeminiProvider, messages: list[Message], *args: object, **kwargs: object
    ) -> Iterator[ChatChunk | ChatResponse]:
        response = reply(messages)
        if response.text:
            yield ChatChunk(text=response.text)
        yield response

    monkeypatch.setattr(GeminiProvider, "send_chat", send_chat)
    monkeypatch.setattr(GeminiProvider, "stream_chat", stream_chat)


def make_settings(**overrides: Any) -> Settings:
    """Return the settings in config.toml, with test URLs and any overrides.

    Args:
        overrides: Settings fields to replace.

    Returns:
        The settings.
    """
    return Settings(
        app_user_agent="gen-ui-tests",
        wikipedia_api_url="https://{wiki}.wikipedia.test/api.php",
        fandom_api_url="https://{wiki}.fandom.test/api.php",
        tvmaze_base_url="https://tvmaze.test",
        llm_provider="gemini",
        gemini_model="gemini-test",
        decider_api="systemone",
        phoenix_collector_endpoint="http://phoenix.test",
        sandbox_proxy_url="http://sandbox-proxy.test:3128",
        sandbox_image="sandbox-test",
        cors_origins=["http://web.test"],
        **overrides,
    )
