"""Tests of the OpenAI adapter through the real SDK, with no network."""

import json
from pathlib import Path
from typing import Any

import httpx2
import pytest
from pydantic import BaseModel

from agent.providers import (
    Attachment,
    ChatChunk,
    ChatResponse,
    ErrorClass,
    Message,
    OpenAIProvider,
    ResponseFailed,
    SignedOut,
    ToolCall,
    ToolResult,
    UnsupportedFile,
    Usage,
    classify_error,
)
from agent.providers.errors import StructuredOutputError
from agent.tool_registry import ToolRegistry
from gen_ui.blocks import BlockAnswer
from src.services import build_services
from src.tools import register_all
from tests.fakes import make_settings


class Title(BaseModel):
    """A structured answer."""

    title: str


def _make_provider(
    *events: dict[str, Any], **overrides: Any
) -> tuple[OpenAIProvider, list[httpx2.Request]]:
    """Return a provider whose API streams the events, and the requests it gets."""
    requests: list[httpx2.Request] = []

    def handle(request: httpx2.Request) -> httpx2.Response:
        requests.append(request)
        body = "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events)
        return httpx2.Response(
            200, text=body, headers={"Content-Type": "text/event-stream"}
        )

    overrides.setdefault("openai_api_key", "test-key")
    provider = OpenAIProvider(make_settings(**overrides), "gpt-test", timeout=None)
    provider.client = provider.client.with_options(
        http_client=httpx2.Client(transport=httpx2.MockTransport(handle))
    )
    return provider, requests


def _complete(*output: dict[str, Any]) -> dict[str, Any]:
    """Return the event that ends a whole reply."""
    usage = {
        "input_tokens": 10,
        "output_tokens": 4,
        "total_tokens": 14,
        "input_tokens_details": {"cached_tokens": 0},
        "output_tokens_details": {"reasoning_tokens": 0},
    }
    response = {"id": "r1", "object": "response", "output": output, "usage": usage}
    return {"type": "response.completed", "response": response}


def _say(text: str) -> dict[str, Any]:
    """Return the output item of a message."""
    content = [{"type": "output_text", "text": text, "annotations": []}]
    return {"type": "message", "id": "m1", "role": "assistant", "content": content}


USER = [Message(role="user", text="Hi")]


def test_stream_keeps_thoughts_out_of_reply() -> None:
    """Text and thoughts stream as chunks; the response has the text and the call."""
    call = {
        "type": "function_call",
        "call_id": "call-7",
        "namespace": "app",
        "name": "find_plot",
        "arguments": '{"title": "Dark"}',
    }
    provider, _ = _make_provider(
        {"type": "response.reasoning_summary_text.delta", "delta": "**Planning**"},
        {"type": "response.output_text.delta", "delta": "Let me "},
        {"type": "response.output_text.delta", "delta": "look."},
        _complete(_say("Let me look."), call),
    )

    *chunks, response = provider.stream_chat(USER)

    assert chunks == [
        ChatChunk(text="**Planning**", is_thought=True),
        ChatChunk(text="Let me "),
        ChatChunk(text="look."),
    ]
    assert isinstance(response, ChatResponse)
    assert response.text == "Let me look."
    assert response.tool_calls == [
        ToolCall(id="call-7", name="find_plot", arguments={"title": "Dark"})
    ]
    assert response.usage == Usage(input_tokens=10, output_tokens=4, total_tokens=14)


def test_request_suits_a_chatgpt_plan() -> None:
    """It streams, stores nothing, groups the tools and sends the whole history."""
    registry = ToolRegistry()
    settings = make_settings()
    register_all(registry, build_services(settings), settings)
    provider, requests = _make_provider(_complete(_say("{}")))
    call = ToolCall(id="call-7", name="find_plot", arguments={"title": "Dark"})
    result = ToolResult(call_id="call-7", name="find_plot", output="A plot.")

    provider.send_chat(
        [
            *USER,
            Message(role="assistant", tool_calls=[call]),
            Message(role="tool", tool_result=result),
            Message(role="assistant", text="Done."),
        ],
        system="Be brief.",
        tools=registry.get_schemas(),
        text_format=BlockAnswer,
    )

    assert str(requests[0].url) == "https://api.openai.com/v1/responses"
    body = json.loads(requests[0].content)
    assert (body["stream"], body["store"]) == (True, False)
    assert body["instructions"] == "Be brief."
    assert body["text"]["format"]["name"] == "BlockAnswer"
    [group] = body["tools"]
    assert group["type"] == "namespace"
    assert [t["name"] for t in group["tools"]] == [
        schema.name for schema in registry.get_schemas()
    ]
    assert body["input"] == [
        {"role": "user", "content": "Hi"},
        {
            "type": "function_call",
            "call_id": "call-7",
            "namespace": group["name"],
            "name": "find_plot",
            "arguments": '{"title": "Dark"}',
        },
        {"type": "function_call_output", "call_id": "call-7", "output": "A plot."},
        {"role": "assistant", "content": "Done."},
    ]


@pytest.mark.parametrize(
    ("event", "expected"),
    [
        (
            {
                "type": "response.failed",
                "response": {
                    "output": [],
                    "error": {
                        "code": "subscription_sharing_usage_limit_exceeded",
                        "message": "Limit reached.",
                    },
                },
            },
            ErrorClass.RATE_LIMITED,
        ),
        (
            {"type": "response.incomplete", "response": {"output": []}},
            ErrorClass.TRANSIENT,
        ),
        ({"type": "error", "code": "oops", "message": "Bad."}, ErrorClass.TRANSIENT),
        (
            {"type": "response.output_text.delta", "delta": "Cut o"},
            ErrorClass.TRANSIENT,
        ),
    ],
)
def test_unfinished_reply_is_an_error(
    event: dict[str, Any], expected: ErrorClass
) -> None:
    """Only a completed reply counts, and a used-up plan reads as a rate limit."""
    provider, _ = _make_provider(event)
    with pytest.raises(ResponseFailed) as failed:
        provider.send_chat(USER)
    assert classify_error(failed.value) is expected


def test_generate_response_checks_the_answer() -> None:
    """The answer is validated, and a miss is a StructuredOutputError."""
    provider, _ = _make_provider(_complete(_say('{"title": "Dark"}')))
    response = provider.generate_response(
        "Name it.", "Hi", Title, model=None, timeout=5
    )
    assert response.output == Title(title="Dark")
    assert response.model == "gpt-test"

    provider, _ = _make_provider(_complete(_say("Dark")))
    with pytest.raises(StructuredOutputError):
        provider.generate_response("Name it.", "Hi", Title, model=None, timeout=5)


def test_login_is_used_only_without_a_key() -> None:
    """A key wins. The login's token never goes to a custom server."""
    provider, requests = _make_provider(
        _complete(_say("Hi")), openai_base_url="https://other.test/v1"
    )
    provider.send_chat(USER)
    assert requests[0].headers["Authorization"] == "Bearer test-key"
    assert requests[0].url.host == "other.test"

    provider, requests = _make_provider(
        openai_api_key=None, openai_base_url="https://other.test/v1"
    )
    assert provider.client.base_url.host == "api.openai.com"
    with pytest.raises(SignedOut):
        provider.send_chat(USER)
    assert requests == []


def test_images_are_inlined_and_other_files_refused(tmp_path: Path) -> None:
    """A local image becomes a data URI, and a URL stays."""
    image = tmp_path / "neo.png"
    image.write_bytes(b"png")
    provider, requests = _make_provider(_complete(_say("Hi")))
    refs = [str(image), "https://img.test/neo.jpg?size=1"]
    files = [Attachment(ref=ref) for ref in refs]
    provider.send_chat([Message(role="user", text="Who?", attachments=files)])

    content = json.loads(requests[0].content)["input"][0]["content"]
    assert [part.get("image_url") for part in content] == [
        None,
        "data:image/png;base64,cG5n",
        "https://img.test/neo.jpg?size=1",
    ]
    with pytest.raises(UnsupportedFile):
        provider.send_chat(
            [Message(role="user", attachments=[Attachment(ref="novel.pdf")])]
        )
