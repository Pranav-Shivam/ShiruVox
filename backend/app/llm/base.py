from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional


@dataclass
class ChatMessage:
    role: str
    content: str


@dataclass
class CompletionResult:
    text: str
    provider: str
    model: str


class LLMProvider(ABC):
    name: str
    default_model: str

    @abstractmethod
    def complete(self, messages: list[ChatMessage], model: Optional[str] = None) -> CompletionResult:
        """Send messages to the provider and return a single completion."""
