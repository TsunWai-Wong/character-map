"""Tests that the Gemini adapter speaks the SDK's types, with no network."""

from google.genai import types

from agent.providers import GeminiProvider, Message, ToolResult
from agent.tool_registry import ToolRegistry
from src.services import build_services
from src.tools import register_all
from tests.fakes import make_settings


def test_tool_schemas_are_valid_declarations() -> None:
    """Each movie tool's schema validates as a Gemini function declaration."""
    registry = ToolRegistry()
    register_all(registry, build_services(make_settings()))
    for schema in registry.get_schemas():
        declaration = types.FunctionDeclaration.model_validate(
            GeminiProvider._build_declaration(schema)
        )
        assert declaration.name == schema.name
        assert declaration.parameters is not None
        assert declaration.parameters.required == schema.parameters.required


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
