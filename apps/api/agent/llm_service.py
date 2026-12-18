"""Call models with retries, backoff and fallback down a chain."""

from __future__ import annotations

import itertools
import logging
import random
import time
from collections.abc import Callable, Iterator
from typing import TYPE_CHECKING, cast

from openinference.semconv.trace import SpanAttributes
from pydantic import BaseModel

from .models import ModelGateway, StructuredResponse, TokenCounter
from .monitoring import get_tracer, set_chat_input, set_chat_output
from .providers import (
    Attachment,
    ChatChunk,
    ChatResponse,
    Message,
    Provider,
)
from .providers.errors import ErrorClass, classify_error
from .providers.fallback import (
    AllModelsFailed,
    CooldownRecord,
    ModelChoice,
    ProviderUnavailable,
    ReplyBroken,
    load_chain,
)
from .providers.model_registry import build_registry
from .tool_registry import ToolSchema

if TYPE_CHECKING:
    from openinference.instrumentation._spans import OpenInferenceSpan

    from src.config import Settings

logger = logging.getLogger(__name__)
tracer = get_tracer(__name__)


class LLMService:
    """Provider-agnostic entry point for model calls.

    Every call starts at the top of the chain and skips resting models.
    """

    def __init__(
        self,
        settings: Settings,
        chain: list[ModelChoice | dict] | None = None,
        model: str | None = None,
        cooldowns: CooldownRecord | None = None,
    ) -> None:
        """Build a service around a chain of models.

        Args:
            settings: Application settings.
            chain: Models to try in order. None reads the chain from settings.
            model: Pin the service to this one model, with no fallback.
            cooldowns: Pass one record to several services so they share rests.
        """
        if chain is None and model is not None:
            chain = [{"provider": settings.llm_provider, "model": model}]
        self.settings = settings
        self.registry = build_registry()
        self.chain = load_chain(settings, self.registry, chain)
        self.cooldowns = cooldowns or CooldownRecord()
        self._providers: dict[tuple[str, str | None], Provider] = {}

    @property
    def token_budget(self) -> int:
        """The budget of the model most likely to take the next call."""
        return self.cooldowns.get_ready_models(self.chain)[0].token_budget

    def send_chat(
        self,
        messages: list[Message],
        system: str | None = None,
        tools: list[ToolSchema] | None = None,
        text_format: type[BaseModel] | None = None,
        model: str | None = None,
    ) -> ChatResponse:
        """Call the best available model, working down the chain.

        Args:
            messages: The conversation.
            system: The system instruction.
            tools: Tools the model may call.
            text_format: A Pydantic model for structured output.
            model: Pin this call to one model, with no fallback.

        Returns:
            The model's response.

        Raises:
            AllModelsFailed: The chain ran out.
        """
        with tracer.start_as_current_span(
            "llm.chat", openinference_span_kind="llm"
        ) as span:
            set_chat_input(span, messages, system)
            response = self._run_chain(
                span,
                model,
                lambda provider, choice: provider.send_chat(
                    messages=messages,
                    system=system,
                    tools=tools,
                    text_format=text_format,
                    model=choice.model,
                ),
            )
            set_chat_output(span, response)
            return response

    def stream_chat(
        self,
        messages: list[Message],
        on_chunk: Callable[[ChatChunk], None],
        system: str | None = None,
        tools: list[ToolSchema] | None = None,
        text_format: type[BaseModel] | None = None,
    ) -> ChatResponse:
        """Call the best available model and stream its reply.

        Retries and fallback stop at the first chunk, so a reply never mixes
        two models.

        Args:
            messages: The conversation.
            on_chunk: Receives each chunk of text or thought.
            system: The system instruction.
            tools: Tools the model may call.
            text_format: A Pydantic model for structured output.

        Returns:
            The model's whole response.

        Raises:
            AllModelsFailed: The chain ran out before a first chunk.
            ReplyBroken: The stream failed after its first chunk.
        """

        def open_stream(
            provider: Provider, choice: ModelChoice
        ) -> Iterator[ChatChunk | ChatResponse]:
            """Open a stream and wait for its first item."""
            items = provider.stream_chat(
                messages=messages,
                system=system,
                tools=tools,
                text_format=text_format,
                model=choice.model,
            )
            return itertools.chain([next(items)], items)

        with tracer.start_as_current_span(
            "llm.chat", openinference_span_kind="llm"
        ) as span:
            set_chat_input(span, messages, system)
            for item in self._guard_reply(self._run_chain(span, None, open_stream)):
                if isinstance(item, ChatResponse):
                    set_chat_output(span, item)
                    return item
                on_chunk(item)
        raise ValueError("The stream ended without a response.")

    def count_tokens(self, text: str) -> int | None:
        """Count a text's tokens with the first ready model that can.

        Args:
            text: The text.

        Returns:
            The tokens, or None if no model can count or every try failed.
        """
        for choice in self.cooldowns.get_ready_models(self.chain):
            try:
                provider = self._build_provider(choice)
                if isinstance(provider, TokenCounter):
                    return provider.count_tokens(text, model=choice.model)
            except Exception as error:
                logger.warning("%s could not count tokens: %s", choice, error)
        return None

    @staticmethod
    def _guard_reply(
        items: Iterator[ChatChunk | ChatResponse],
    ) -> Iterator[ChatChunk | ChatResponse]:
        """Yield a reply's items, and raise ReplyBroken if the stream fails."""
        try:
            yield from items
        except Exception as error:
            raise ReplyBroken(f"{type(error).__name__}: {error}") from error

    def generate_response[T: BaseModel](
        self,
        system: str,
        prompt: str,
        response_model: type[T],
        *,
        model: str | None,
        timeout: float,
    ) -> StructuredResponse[T]:
        """Get one validated response, working down the chain.

        Output that misses response_model raises at once, with no retry.

        Args:
            system: The system text.
            prompt: The user text.
            response_model: The Pydantic model the response must match.
            model: Pin this call to one model, with no fallback.
            timeout: Seconds to wait on each attempt.

        Returns:
            The validated response.
        """

        def call_provider(
            provider: Provider, choice: ModelChoice
        ) -> StructuredResponse[T]:
            """Ask one provider for a structured response."""
            gateway = cast(ModelGateway, provider)
            return gateway.generate_response(
                system, prompt, response_model, model=choice.model, timeout=timeout
            )

        with tracer.start_as_current_span(
            "llm.generate", openinference_span_kind="chain"
        ) as span:
            return self._run_chain(span, model, call_provider)

    def _run_chain[R](
        self,
        span: OpenInferenceSpan,
        model: str | None,
        call: Callable[[Provider, ModelChoice], R],
    ) -> R:
        """Run a call against the chain with retries, backoff and fallback."""
        chain = self._select_chain(model)
        failures: list[tuple[ModelChoice, Exception]] = []
        waited = 0.0

        for choice in self.cooldowns.get_ready_models(chain):
            for attempt in range(1, choice.max_attempts + 1):
                try:
                    provider = self._build_provider(choice)
                    response = call(provider, choice)
                except Exception as error:
                    failures.append((choice, error))
                    error_class = classify_error(error)

                    # Every model would reject this the same way.
                    if error_class is ErrorClass.PERMANENT:
                        raise

                    # Try the next model now rather than wait on this one.
                    if error_class in (
                        ErrorClass.UNAVAILABLE,
                        ErrorClass.RATE_LIMITED,
                    ):
                        self._rest_model(
                            span,
                            choice,
                            error,
                            "unavailable",
                            self.settings.llm_unavailable_rest_seconds,
                        )
                        break
                    if attempt == choice.max_attempts:
                        self._rest_model(
                            span,
                            choice,
                            error,
                            "out of attempts",
                            self.settings.llm_exhausted_rest_seconds,
                        )
                        break
                    waited += self._wait_backoff(span, choice, error, attempt)
                else:
                    # Index in the full chain, so a backup never reads as 0.
                    self._record_answer(
                        span,
                        choice,
                        provider,
                        chain.index(choice),
                        attempt - 1,
                        waited,
                    )
                    return response

        raise AllModelsFailed(failures) from failures[-1][1]

    def _select_chain(self, model: str | None) -> list[ModelChoice]:
        """Return the chain for one call. A model override pins it."""
        if model is None:
            return self.chain
        return [self.chain[0].model_copy(update={"model": model})]

    def _build_provider(self, choice: ModelChoice) -> Provider:
        """Build a choice's adapter the first time it is needed.

        Lazy, so nobody needs credentials for every provider in the chain.
        """
        if choice.key not in self._providers:
            try:
                self._providers[choice.key] = self.registry.get_provider(
                    choice.provider
                )(self.settings, model=choice.model, timeout=choice.timeout)
            except Exception as error:
                raise ProviderUnavailable(
                    f"{choice} could not be built: {error}"
                ) from error
        return self._providers[choice.key]

    def _rest_model(
        self,
        span: OpenInferenceSpan,
        choice: ModelChoice,
        error: Exception,
        reason: str,
        rest_seconds: float,
    ) -> None:
        """Rest a model and hand the call to the next one."""
        self.cooldowns.rest_model(choice, rest_seconds)
        span.add_event(
            "failover",
            {"model": str(choice), "reason": reason, "error": type(error).__name__},
        )
        logger.warning(
            "%s %s (%s); resting it %.0fs and trying the next model",
            choice,
            reason,
            type(error).__name__,
            rest_seconds,
        )

    def _wait_backoff(
        self,
        span: OpenInferenceSpan,
        choice: ModelChoice,
        error: Exception,
        attempt: int,
    ) -> float:
        """Sleep before retrying a model, and return the delay."""
        delay = self.settings.llm_backoff_seconds * 2 ** (attempt - 1)
        # Half random, so parallel callers do not retry together.
        delay = delay / 2 + random.uniform(0, delay / 2)
        span.add_event(
            "retry",
            {
                "model": str(choice),
                "attempt": attempt,
                "error": type(error).__name__,
                "delay_s": round(delay, 3),
            },
        )
        logger.warning(
            "%s failed (%s), attempt %d/%d, retrying in %.1fs",
            choice,
            type(error).__name__,
            attempt,
            choice.max_attempts,
            delay,
        )
        time.sleep(delay)
        return delay

    @staticmethod
    def _record_answer(
        span: OpenInferenceSpan,
        choice: ModelChoice,
        provider: Provider,
        depth: int,
        retries: int,
        waited: float,
    ) -> None:
        """Note which model answered and what it took."""
        span.set_attribute(SpanAttributes.LLM_PROVIDER, choice.provider)
        span.set_attribute(
            SpanAttributes.LLM_MODEL_NAME, choice.model or provider.default_model
        )
        span.set_attribute("llm.fallback_depth", depth)
        span.set_attribute("retry.count", retries)
        span.set_attribute("retry.wait_seconds", round(waited, 3))

    @staticmethod
    def build_user_message(text: str, files: list[str] | None = None) -> Message:
        """Build one user turn.

        Args:
            text: The message text.
            files: Paths or URLs to attach.

        Returns:
            The message.
        """
        return Message(
            role="user",
            text=text,
            attachments=[Attachment(ref=file) for file in (files or [])],
        )
