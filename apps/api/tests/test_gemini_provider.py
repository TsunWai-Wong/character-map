"""Tests that the Gemini adapter speaks the SDK's types, with no network."""

from collections.abc import Iterator

import pytest
from google.genai import types

from agent.providers import (
    ChatChunk,
    ChatResponse,
    GeminiProvider,
    Message,
    ToolResult,
    Usage,
)
from agent.tool_registry import ToolRegistry
from gen_ui.blocks import BlockAnswer
from src.services import build_services
from src.tools import register_all
from tests.fakes import make_settings


def test_tool_schemas_are_valid_declarations() -> None:
    """Each movie tool's schema validates as a Gemini function declaration."""
    registry = ToolRegistry()
    settings = make_settings()
    register_all(registry, build_services(settings), settings)
    for schema in registry.get_schemas():
        declaration = types.FunctionDeclaration.model_validate(
            GeminiProvider._build_declaration(schema)
        )
        assert declaration.name == schema.name
        assert declaration.parameters is not None
        assert declaration.parameters.required == schema.parameters.required


def test_config_sends_tools_with_answer_schema() -> None:
    """One request carries both the tools and the block schema, as JSON Schema."""
    registry = ToolRegistry()
    settings = make_settings()
    register_all(registry, build_services(settings), settings)
    provider = GeminiProvider(make_settings(gemini_api_key="test-key"), timeout=None)

    config = types.GenerateContentConfig(
        **provider._build_config(None, registry.get_schemas(), BlockAnswer)
    )

    assert config.tools
    assert config.response_mime_type == "application/json"
    assert config.response_json_schema == BlockAnswer.model_json_schema()


def test_call_id_and_signature_round_trip() -> None:
    """A Gemini 3 call keeps its id and signature, and its result echoes the id."""
    response = types.GenerateContentResponse(
        candidates=[
            types.Candidate(
                content=types.Content(
                    role="model",
                    parts=[
                        types.Part(
                            function_call=types.FunctionCall(
                                id="call-7",
                                name="find_plot",
                                args={"title": "Dark", "kind": "series"},
                            ),
                            thought_signature=b"signature",
                        )
                    ],
                )
            )
        ]
    )
    call = GeminiProvider._parse_response(response).tool_calls[0]
    assert call.id == "call-7"

    provider = GeminiProvider(make_settings(gemini_api_key="test-key"), timeout=None)
    contents = provider._build_contents(
        [
            Message(role="assistant", tool_calls=[call]),
            Message(
                role="tool",
                tool_result=ToolResult(call_id=call.id, name=call.name, output="{}"),
            ),
        ]
    )
    model_part = types.Content.model_validate(contents[0]).parts
    tool_part = types.Content.model_validate(contents[1]).parts
    assert model_part and tool_part
    assert model_part[0].function_call is not None
    assert model_part[0].function_call.id == "call-7"
    assert model_part[0].thought_signature == b"signature"
    assert tool_part[0].function_response is not None
    assert tool_part[0].function_response.id == "call-7"


def test_stream_keeps_thoughts_out_of_reply(monkeypatch: pytest.MonkeyPatch) -> None:
    """Text and thoughts stream as chunks; the response has the text and the call."""
    parts = [
        types.Part(text="**Planning**", thought=True),
        types.Part(text="Let me "),
        types.Part(text="look."),
        types.Part(function_call=types.FunctionCall(id="call-7", name="find_plot")),
        # Gemini ends each stream with an empty text.
        types.Part(text=""),
    ]
    configs: list[types.GenerateContentConfig] = []

    def generate_content_stream(
        *, config: types.GenerateContentConfig, **kwargs: object
    ) -> Iterator[types.GenerateContentResponse]:
        configs.append(config)
        for part in parts:
            yield types.GenerateContentResponse(
                candidates=[types.Candidate(content=types.Content(parts=[part]))]
            )
        yield types.GenerateContentResponse(
            usage_metadata=types.GenerateContentResponseUsageMetadata(
                prompt_token_count=10, candidates_token_count=4, total_token_count=20
            )
        )

    provider = GeminiProvider(
        make_settings(gemini_api_key="test-key", gemini_thinking_level="medium"),
        timeout=None,
    )
    monkeypatch.setattr(
        provider.client.models, "generate_content_stream", generate_content_stream
    )

    *chunks, response = provider.stream_chat([Message(role="user", text="Hi")])

    assert chunks == [
        ChatChunk(text="**Planning**", is_thought=True),
        ChatChunk(text="Let me "),
        ChatChunk(text="look."),
    ]
    assert isinstance(response, ChatResponse)
    assert response.text == "Let me look."
    assert [call.id for call in response.tool_calls] == ["call-7"]
    assert response.usage == Usage(input_tokens=10, output_tokens=4, total_tokens=20)
    thinking = configs[0].thinking_config
    assert thinking is not None
    assert thinking.include_thoughts
    assert thinking.thinking_level is types.ThinkingLevel.MEDIUM


def test_count_tokens_asks_the_sdk_for_the_model() -> None:
    """The text goes to the SDK's count call, for the given model or the default."""
    asked: list[tuple[str, str]] = []

    class Models:
        def count_tokens(
            self, *, model: str, contents: str
        ) -> types.CountTokensResponse:
            asked.append((model, contents))
            return types.CountTokensResponse(total_tokens=len(contents))

    class Client:
        models = Models()

    provider = GeminiProvider(make_settings(gemini_api_key="test-key"), timeout=None)
    provider.client = Client()  # type: ignore[assignment]  # A stand-in for the SDK.

    assert provider.count_tokens("abc", model="other") == 3
    assert provider.count_tokens("abcd", model=None) == 4
    assert asked == [("other", "abc"), (provider.default_model, "abcd")]
