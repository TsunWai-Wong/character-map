"""Tests that a streamed call falls back only before its first chunk."""

from collections.abc import Iterator

import pytest

from agent.llm_service import LLMService
from agent.providers import (
    ChatChunk,
    ChatResponse,
    GeminiProvider,
    ProviderUnavailable,
    ReplyBroken,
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
    """A failure partway raises ReplyBroken, so no second model adds to the reply."""
    llm, called = _fail_first_model(monkeypatch, ChatChunk(text="Mar"))
    sent: list[ChatChunk] = []

    with pytest.raises(ReplyBroken) as broken:
        llm.stream_chat([], sent.append)

    assert isinstance(broken.value.__cause__, ProviderUnavailable)
    assert called == ["first"]
    assert sent == [ChatChunk(text="Mar")]


def test_failing_listener_is_not_a_broken_reply(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An error from the caller's own chunk handler raises as it is."""
    llm, _ = _fail_first_model(monkeypatch)

    def refuse(chunk: ChatChunk) -> None:
        raise KeyError("listener")

    with pytest.raises(KeyError):
        llm.stream_chat([], refuse)


def _count_with(
    monkeypatch: pytest.MonkeyPatch, *results: int | Exception
) -> tuple[LLMService, list[str | None]]:
    """Build a two-model service whose models count with these results, in order.

    Returns:
        The service, and the models asked to count.
    """
    asked: list[str | None] = []
    queue = list(results)

    def count_tokens(self: GeminiProvider, text: str, *, model: str | None) -> int:
        asked.append(model)
        result = queue.pop(0)
        if isinstance(result, Exception):
            raise result
        return result

    monkeypatch.setattr(GeminiProvider, "count_tokens", count_tokens)
    chain = [{"provider": "gemini", "model": model} for model in ("first", "second")]
    settings = make_settings(gemini_api_key="test-key", llm_chain=chain)
    return LLMService(settings), asked


def test_first_model_counts_tokens(monkeypatch: pytest.MonkeyPatch) -> None:
    """One model counts, and the rest are not asked."""
    llm, asked = _count_with(monkeypatch, 42)

    assert llm.count_tokens("text") == 42
    assert asked == ["first"]


def test_next_model_counts_when_the_first_cannot(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A failed count tries the next model, and none left gives None."""
    llm, asked = _count_with(monkeypatch, ValueError("no"), 7)

    assert llm.count_tokens("text") == 7
    assert asked == ["first", "second"]

    llm, asked = _count_with(monkeypatch, ValueError("no"), ValueError("no"))
    assert llm.count_tokens("text") is None
    assert asked == ["first", "second"]


def test_service_without_credentials_counts_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A model that cannot be built is skipped, so the count is None."""
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    llm = LLMService(make_settings(gemini_api_key=None))

    assert llm.count_tokens("text") is None
