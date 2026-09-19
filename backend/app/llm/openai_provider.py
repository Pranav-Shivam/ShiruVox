from typing import Iterator, Optional

import openai
from openai import OpenAI

from app.llm.base import ChatMessage, CompletionResult, LLMError, LLMProvider, _ensure_stream_yielded, _ensure_text
from core.config import get_settings


class OpenAIProvider(LLMProvider):
    name = "openai"

    def __init__(self, api_key: str) -> None:
        self._client = OpenAI(api_key=api_key)
        self.default_model = get_settings().llm_openai_default_model

    @staticmethod
    def _to_openai_messages(messages: list[ChatMessage]) -> list[dict]:
        import base64
        result = []
        for m in messages:
            if m.image is None:
                result.append({"role": m.role, "content": m.content})
            else:
                encoded = base64.b64encode(m.image).decode("ascii")
                result.append({
                    "role": m.role,
                    "content": [
                        {"type": "text", "text": m.content},
                        {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{encoded}"}},
                    ],
                })
        return result

    def complete(self, messages: list[ChatMessage], model: Optional[str] = None) -> CompletionResult:
        chosen_model = model or self.default_model
        try:
            response = self._client.chat.completions.create(
                model=chosen_model,
                messages=self._to_openai_messages(messages),
            )
        except openai.OpenAIError as exc:
            raise LLMError(f"OpenAI request failed: {exc}") from exc
        text = _ensure_text(response.choices[0].message.content)
        return CompletionResult(text=text, provider=self.name, model=chosen_model)

    def stream(self, messages: list[ChatMessage], model: Optional[str] = None) -> Iterator[str]:
        chosen_model = model or self.default_model
        yielded = False
        try:
            response_stream = self._client.chat.completions.create(
                model=chosen_model,
                messages=self._to_openai_messages(messages),
                stream=True,
            )
            for chunk in response_stream:
                delta = chunk.choices[0].delta.content
                if delta:
                    yielded = True
                    yield delta
        except openai.OpenAIError as exc:
            raise LLMError(f"OpenAI streaming request failed: {exc}") from exc
        _ensure_stream_yielded(yielded)
