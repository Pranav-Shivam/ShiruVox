from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Iterator, Optional


class LLMError(Exception):
    """Raised for any LLM provider failure — missing config, SDK error, or empty completion."""


@dataclass
class ChatMessage:
    role: str
    content: str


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
