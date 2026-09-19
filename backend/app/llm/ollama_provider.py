from typing import Iterator, Optional

import ollama
from ollama import Client

from app.llm.base import ChatMessage, CompletionResult, LLMError, LLMProvider, NotSupportedError, _ensure_stream_yielded, _ensure_text
from core.config import get_settings


class OllamaProvider(LLMProvider):
    name = "ollama"

    def __init__(self, host: str = "http://localhost:11434") -> None:
        self._client = Client(host=host)
        self.default_model = get_settings().llm_ollama_default_model

    def complete(self, messages: list[ChatMessage], model: Optional[str] = None) -> CompletionResult:
        if any(m.image is not None for m in messages):
            raise NotSupportedError("Ollama provider does not support image input in this app.")
        chosen_model = model or self.default_model
        try:
            response = self._client.chat(
                model=chosen_model,
                messages=[{"role": m.role, "content": m.content} for m in messages],
            )
        except ollama.ResponseError as exc:
            raise LLMError(f"Ollama request failed: {exc}") from exc
        text = _ensure_text(response.message.content)
        return CompletionResult(text=text, provider=self.name, model=chosen_model)

    def stream(self, messages: list[ChatMessage], model: Optional[str] = None) -> Iterator[str]:
        if any(m.image is not None for m in messages):
            raise NotSupportedError("Ollama provider does not support image input in this app.")
        chosen_model = model or self.default_model
        yielded = False
        try:
            for chunk in self._client.chat(
                model=chosen_model,
                messages=[{"role": m.role, "content": m.content} for m in messages],
                stream=True,
            ):
                if chunk.message.content:
                    yielded = True
                    yield chunk.message.content
        except ollama.ResponseError as exc:
            raise LLMError(f"Ollama streaming request failed: {exc}") from exc
        _ensure_stream_yielded(yielded)
