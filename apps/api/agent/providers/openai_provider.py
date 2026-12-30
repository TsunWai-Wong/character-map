"""Adapter for OpenAI's Responses API."""

from __future__ import annotations

import base64
import json
import mimetypes
from collections.abc import Iterator
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import urlparse

from pydantic import BaseModel, ValidationError

from ..models import JsonObject, StructuredResponse
from ..tool_registry import ToolSchema
from .base import (
    ChatChunk,
    ChatResponse,
    Message,
    ToolCall,
    UnsupportedFile,
    Usage,
)
from .chatgpt_login import ChatGPTLogin
from .errors import ResponseFailed, StructuredOutputError

if TYPE_CHECKING:
    from openai import OpenAI
    from openai.types.responses import Response

    from src.config import Settings

IMAGE_SUFFIXES = frozenset({".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".tiff"})

# A ChatGPT plan only takes tools that are in a named group.
TOOL_GROUP = "app"


class OpenAIProvider:
    """Translate neutral Messages to and from the Responses API.

    Every request streams and is not stored, as a ChatGPT plan requires.
    """

    client: OpenAI
    default_model: str

    def __init__(
        self,
        settings: Settings,
        model: str | None = None,
        *,
        timeout: float | None,
    ) -> None:
        """Build the client. Without an API key, it uses the ChatGPT login.

        Args:
            settings: Application settings.
            model: The default model. None uses the configured one.
            timeout: Seconds before a request is abandoned. None means no limit.

        Raises:
            ValueError: No model is given or configured.
        """
        # Imported here so the package loads without the SDK installed.
        from openai import OpenAI

        default_model = model or settings.openai_model
        if not default_model:
            raise ValueError("Set OPENAI_MODEL or give the chain entry a model.")
        api_key = settings.openai_api_key
        # max_retries=0: LLMService runs the only retry loop.
        self.client = OpenAI(
            # A login's token goes to OpenAI only, never to another server.
            base_url=settings.openai_base_url if api_key else settings.chatgpt_resource,
            # The SDK asks for the login's token before each request.
            api_key=api_key.get_secret_value()
            if api_key
            else ChatGPTLogin(settings).get_access_token,
            max_retries=0,
            timeout=timeout,
        )
        self.default_model = default_model
        self._reasoning_effort = settings.openai_reasoning_effort

    def send_chat(
        self,
        messages: list[Message],
        system: str | None = None,
        tools: list[ToolSchema] | None = None,
        text_format: type[BaseModel] | None = None,
        model: str | None = None,
    ) -> ChatResponse:
        """Send one turn. See Provider.send_chat."""
        items = self.stream_chat(messages, system, tools, text_format, model)
        return self._read_reply(items)

    def stream_chat(
        self,
        messages: list[Message],
        system: str | None = None,
        tools: list[ToolSchema] | None = None,
        text_format: type[BaseModel] | None = None,
        model: str | None = None,
    ) -> Iterator[ChatChunk | ChatResponse]:
        """Send one turn and stream the reply. See Provider.stream_chat."""
        return self._stream_reply(
            self._build_request(messages, system, tools, text_format, model)
        )

    def generate_response[T: BaseModel](
        self,
        system: str,
        prompt: str,
        response_model: type[T],
        *,
        model: str | None,
        timeout: float,
    ) -> StructuredResponse[T]:
        """Generate one response and validate it as ``response_model``.

        Args:
            system: The system text.
            prompt: The user text.
            response_model: The Pydantic model the response must match.
            model: The model to use. None uses this provider's default.
            timeout: Seconds to wait for OpenAI.

        Returns:
            The validated response with its model and usage.

        Raises:
            StructuredOutputError: The response is empty or does not match.
        """
        request = self._build_request(
            [Message(role="user", text=prompt)], system, None, response_model, model
        )
        reply = self._read_reply(self._stream_reply({**request, "timeout": timeout}))
        try:
            output = response_model.model_validate_json(reply.text or "")
        except ValidationError as error:
            raise StructuredOutputError(
                f"OpenAI output did not match {response_model.__name__}"
            ) from error
        return StructuredResponse(
            output=output, model=request["model"], usage=reply.usage
        )

    @staticmethod
    def _read_reply(items: Iterator[ChatChunk | ChatResponse]) -> ChatResponse:
        """Read a stream to its whole response."""
        return next(item for item in items if isinstance(item, ChatResponse))

    def _stream_reply(self, request: JsonObject) -> Iterator[ChatChunk | ChatResponse]:
        """Send a request. Yield each chunk of the reply, then the whole reply.

        Raises:
            ResponseFailed: The reply ended early.
        """
        for event in self.client.responses.create(stream=True, **request):
            if event.type == "response.output_text.delta":
                yield ChatChunk(text=event.delta)
            elif event.type == "response.reasoning_summary_text.delta":
                yield ChatChunk(text=event.delta, is_thought=True)
            elif event.type == "response.completed":
                yield self._parse_response(event.response)
                return
            elif event.type == "error":
                raise ResponseFailed(event.code, event.message)
            elif event.type in ("response.failed", "response.incomplete"):
                error = event.response.error
                raise ResponseFailed(
                    error.code if error else None,
                    error.message if error else event.type,
                )
        raise ResponseFailed(None, "The stream ended early.")

    def _build_request(
        self,
        messages: list[Message],
        system: str | None,
        tools: list[ToolSchema] | None,
        text_format: type[BaseModel] | None,
        model: str | None,
    ) -> JsonObject:
        """Build the fields of one request."""
        # Private in the SDK, but the only way to get a schema OpenAI accepts.
        from openai.lib._parsing._responses import type_to_text_format_param

        reasoning = {"summary": "auto"}
        if self._reasoning_effort is not None:
            reasoning["effort"] = self._reasoning_effort
        request: JsonObject = {
            "model": model or self.default_model,
            "input": [item for m in messages for item in self._build_items(m)],
            "reasoning": reasoning,
            "store": False,
        }
        if system is not None:
            request["instructions"] = system
        if tools:
            request["tools"] = [
                {
                    "type": "namespace",
                    "name": TOOL_GROUP,
                    "description": "The app's tools.",
                    "tools": [self._build_function_tool(tool) for tool in tools],
                }
            ]
        if text_format is not None:
            request["text"] = {"format": type_to_text_format_param(text_format)}
        return request

    def _build_items(self, message: Message) -> list[JsonObject]:
        """Translate one Message. Each tool call is an item of its own."""
        result = message.tool_result
        if message.role == "tool" and result:
            return [
                {
                    "type": "function_call_output",
                    "call_id": result.call_id,
                    "output": result.output,
                }
            ]

        if message.role == "assistant":
            said = [{"role": "assistant", "content": message.text}]
            calls = [
                {
                    "type": "function_call",
                    "call_id": call.id,
                    "namespace": TOOL_GROUP,
                    "name": call.name,
                    "arguments": json.dumps(call.arguments),
                }
                for call in message.tool_calls
            ]
            return [*(said if message.text else []), *calls]

        if not message.attachments:
            return [{"role": "user", "content": message.text}]
        return [
            {
                "role": "user",
                "content": [
                    {"type": "input_text", "text": message.text},
                    *(self._build_image_part(a.ref) for a in message.attachments),
                ],
            }
        ]

    @staticmethod
    def _build_image_part(file: str) -> JsonObject:
        """Build an image part from a local path, a URL or a data URI.

        Raises:
            UnsupportedFile: The file is not an image.
        """
        url = file
        if not file.startswith("data:"):
            is_url = "://" in file
            suffix = Path(urlparse(file).path if is_url else file).suffix.lower()
            if suffix not in IMAGE_SUFFIXES:
                raise UnsupportedFile(
                    f"{file!r}: this provider only sends images "
                    f"({', '.join(sorted(IMAGE_SUFFIXES))})."
                )
            if not is_url:
                mime = mimetypes.guess_type(file)[0] or "image/png"
                encoded = base64.b64encode(Path(file).read_bytes()).decode()
                url = f"data:{mime};base64,{encoded}"
        return {"type": "input_image", "detail": "auto", "image_url": url}

    @staticmethod
    def _build_function_tool(schema: ToolSchema) -> JsonObject:
        """Translate a neutral tool schema into a function tool."""
        # exclude_none, or the API rejects "items": null. Not strict, because
        # strict would make every parameter required.
        return {
            "type": "function",
            "strict": False,
            **schema.model_dump(exclude_none=True),
        }

    @staticmethod
    def _parse_response(response: Response) -> ChatResponse:
        """Flatten a whole response into a ChatResponse."""
        usage = response.usage
        return ChatResponse(
            text=response.output_text or None,
            tool_calls=[
                ToolCall(
                    id=item.call_id,
                    name=item.name,
                    arguments=json.loads(item.arguments or "{}"),
                )
                for item in response.output
                if item.type == "function_call"
            ],
            usage=Usage(
                input_tokens=usage.input_tokens,
                output_tokens=usage.output_tokens,
                total_tokens=usage.total_tokens,
            )
            if usage
            else None,
            raw=response,
        )
