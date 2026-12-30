"""Model providers: neutral types, adapters and the fallback chain."""

from .base import (
    Attachment,
    ChatChunk,
    ChatResponse,
    Message,
    Provider,
    ToolCall,
    ToolResult,
    UnsupportedFile,
    Usage,
)
from .chatgpt_login import ChatGPTLogin, LoginFailed, SignedOut
from .errors import ErrorClass, ResponseFailed, classify_error
from .fallback import (
    AllModelsFailed,
    CooldownRecord,
    ModelChoice,
    ProviderUnavailable,
    ReplyBroken,
    load_chain,
)
from .gemini_provider import GeminiProvider
from .model_registry import ModelProviderRegistry, build_registry
from .openai_provider import OpenAIProvider

__all__ = [
    "AllModelsFailed",
    "Attachment",
    "ChatChunk",
    "ChatGPTLogin",
    "ChatResponse",
    "CooldownRecord",
    "ErrorClass",
    "Message",
    "GeminiProvider",
    "LoginFailed",
    "ModelChoice",
    "ModelProviderRegistry",
    "OpenAIProvider",
    "Provider",
    "ProviderUnavailable",
    "ReplyBroken",
    "ResponseFailed",
    "SignedOut",
    "ToolCall",
    "ToolResult",
    "UnsupportedFile",
    "Usage",
    "build_registry",
    "classify_error",
    "load_chain",
]
