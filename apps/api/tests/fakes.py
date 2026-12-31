"""Helpers shared by the tests."""

import json
import tempfile
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

from agent.models import JsonObject
from agent.providers import ChatChunk, ChatResponse, GeminiProvider, Message
from src.config import Settings


def script_model(
    monkeypatch: pytest.MonkeyPatch, reply: Callable[[list[Message]], ChatResponse]
) -> None:
    """Make Gemini answer with reply. A streamed call gets its text as a block.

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
            answer = write_answer(response.text)
            response = response.model_copy(update={"text": answer})
            yield ChatChunk(text=answer)
        yield response

    monkeypatch.setattr(GeminiProvider, "send_chat", send_chat)
    monkeypatch.setattr(GeminiProvider, "stream_chat", stream_chat)


def write_answer(*blocks: str | JsonObject) -> str:
    """Return the JSON of an answer. A text becomes a message block."""
    return json.dumps(
        {
            "blocks": [
                {"type": "message", "text": block} if isinstance(block, str) else block
                for block in blocks
            ]
        }
    )


def make_settings(**overrides: Any) -> Settings:
    """Return the settings in config.toml, with test URLs and any overrides.

    Args:
        overrides: Settings fields to replace.

    Returns:
        The settings.
    """
    # A new folder, so no test reads or deletes the real documents or login.
    folder = Path(tempfile.mkdtemp())
    overrides.setdefault("documents_dir", folder / "documents")
    overrides.setdefault("chatgpt_login_file", folder / "login.json")
    overrides.setdefault("document_chunk_interval_seconds", 0.0)
    return Settings(
        app_user_agent="gen-ui-tests",
        wikipedia_api_url="https://{wiki}.wikipedia.test/api.php",
        fandom_api_url="https://{wiki}.fandom.test/api.php",
        tvmaze_base_url="https://tvmaze.test",
        tmdb_api_url="https://tmdb.test/3",
        tmdb_image_url="https://img.tmdb.test/w500",
        llm_provider="gemini",
        gemini_model="gemini-test",
        decider_api="systemone",
        phoenix_collector_endpoint="http://phoenix.test",
        sandbox_proxy_url="http://sandbox-proxy.test:3128",
        sandbox_image="sandbox-test",
        cors_origins=["http://web.test"],
        cookie_secret="test-secret",
        # TestClient sends a Secure cookie back only over HTTPS.
        cookie_secure=False,
        **overrides,
    )
