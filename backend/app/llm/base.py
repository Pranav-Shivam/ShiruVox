from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Iterator, Optional


class LLMError(Exception):
    """Raised for any LLM provider failure — missing config, SDK error, or empty completion."""


class NotSupportedError(LLMError):
    """Raised when a provider is asked to do something it structurally cannot,
    e.g. an image-input call against a provider with no vision support."""


@dataclass
class ChatMessage:
    role: str
    content: str
    image: Optional[bytes] = None


@dataclass
class CompletionResult:
    text: str
    provider: str
    model: str


def _ensure_text(text: Optional[str]) -> str:
    if not text:
        raise LLMError("LLM provider returned an empty completion.")
    return text


def _ensure_stream_yielded(yielded: bool) -> None:
    if not yielded:
        raise LLMError("LLM provider returned an empty streaming completion.")


class LLMProvider(ABC):
    name: str
    default_model: str

    @abstractmethod
    def complete(self, messages: list[ChatMessage], model: Optional[str] = None) -> CompletionResult:
        """Send messages to the provider and return a single completion."""

    @abstractmethod
    def stream(self, messages: list[ChatMessage], model: Optional[str] = None) -> Iterator[str]:
        """Send messages to the provider and yield text chunks as they arrive."""
