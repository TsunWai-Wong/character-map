"""Tests that a streamed call falls back only before its first chunk."""

from collections.abc import Iterator

import pytest

from agent.llm_service import LLMService
from agent.providers import (
    ChatChunk,
    ChatResponse,
    GeminiProvider,
    ProviderUnavailable,
)
from tests.fakes import make_settings


def _fail_first_model(
    monkeypatch: pytest.MonkeyPatch, *chunks: ChatChunk
) -> tuple[LLMService, list[str | None]]:
    """Build a two-model service whose first model fails after some chunks.

    Args:
        monkeypatch: Patches the provider.
        *chunks: What the first model streams before it fails.

    Returns:
        The service, and the models it called.
    """
    called: list[str | None] = []

    def stream_chat(
        self: GeminiProvider, *, model: str | None, **kwargs: object
    ) -> Iterator[ChatChunk | ChatResponse]:
        called.append(model)
        if model == "first":
            yield from chunks
            raise ProviderUnavailable("down")
        yield ChatChunk(text="Jonas.")
        yield ChatResponse(text="Jonas.")

    monkeypatch.setattr(GeminiProvider, "stream_chat", stream_chat)
    chain = [{"provider": "gemini", "model": model} for model in ("first", "second")]
    settings = make_settings(gemini_api_key="test-key", llm_chain=chain)
    return LLMService(settings), called


def test_stream_falls_back_before_first_chunk(monkeypatch: pytest.MonkeyPatch) -> None:
    """The next model answers when the first fails with nothing sent."""
    llm, called = _fail_first_model(monkeypatch)
    sent: list[ChatChunk] = []

    response = llm.stream_chat([], sent.append)

    assert called == ["first", "second"]
    assert sent == [ChatChunk(text="Jonas.")]
    assert response.text == "Jonas."


def test_stream_fails_after_first_chunk(monkeypatch: pytest.MonkeyPatch) -> None:
    """A failure partway raises, so no second model adds to the reply."""
    llm, called = _fail_first_model(monkeypatch, ChatChunk(text="Mar"))
    sent: list[ChatChunk] = []

    with pytest.raises(ProviderUnavailable):
        llm.stream_chat([], sent.append)

    assert called == ["first"]
    assert sent == [ChatChunk(text="Mar")]
