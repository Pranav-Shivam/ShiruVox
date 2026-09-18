from typing import Iterator, Optional

import anthropic
from anthropic import Anthropic

from app.llm.base import ChatMessage, CompletionResult, LLMError, LLMProvider, _ensure_stream_yielded, _ensure_text
from core.config import get_settings


class AnthropicProvider(LLMProvider):
    name = "anthropic"

    def __init__(self, api_key: str) -> None:
        self._client = Anthropic(api_key=api_key)
        self.default_model = get_settings().llm_anthropic_default_model

    @staticmethod
    def _to_anthropic_content(message: "ChatMessage"):
        import base64
        if message.image is None:
            return message.content
        encoded = base64.b64encode(message.image).decode("ascii")
        return [
            {"type": "text", "text": message.content},
            {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": encoded}},
        ]

    def complete(self, messages: list[ChatMessage], model: Optional[str] = None) -> CompletionResult:
        chosen_model = model or self.default_model
        system_parts = [m.content for m in messages if m.role == "system"]
        turns = [{"role": m.role, "content": self._to_anthropic_content(m)} for m in messages if m.role != "system"]
        kwargs = {"model": chosen_model, "max_tokens": 1024, "messages": turns}
        if system_parts:
            kwargs["system"] = "\n".join(system_parts)
        try:
            response = self._client.messages.create(**kwargs)
        except anthropic.AnthropicError as exc:
            raise LLMError(f"Anthropic request failed: {exc}") from exc
        if not response.content:
            raise LLMError("Anthropic returned an empty completion.")
        text = _ensure_text(response.content[0].text)
        return CompletionResult(text=text, provider=self.name, model=chosen_model)

    def stream(self, messages: list[ChatMessage], model: Optional[str] = None) -> Iterator[str]:
        chosen_model = model or self.default_model
        system_parts = [m.content for m in messages if m.role == "system"]
        turns = [{"role": m.role, "content": self._to_anthropic_content(m)} for m in messages if m.role != "system"]
        kwargs = {"model": chosen_model, "max_tokens": 1024, "messages": turns}
        if system_parts:
            kwargs["system"] = "\n".join(system_parts)
        yielded = False
        try:
            with self._client.messages.stream(**kwargs) as stream:
                for text in stream.text_stream:
                    if text:
                        yielded = True
                    yield text
        except anthropic.AnthropicError as exc:
            raise LLMError(f"Anthropic streaming request failed: {exc}") from exc
        _ensure_stream_yielded(yielded)
