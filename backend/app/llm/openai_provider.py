from typing import Optional

import openai
from openai import OpenAI

from app.llm.base import ChatMessage, CompletionResult, LLMError, LLMProvider, _ensure_text


class OpenAIProvider(LLMProvider):
    name = "openai"
    default_model = "gpt-4o-mini"

    def __init__(self, api_key: str) -> None:
        self._client = OpenAI(api_key=api_key)

    def complete(self, messages: list[ChatMessage], model: Optional[str] = None) -> CompletionResult:
        chosen_model = model or self.default_model
        try:
            response = self._client.chat.completions.create(
                model=chosen_model,
                messages=[{"role": m.role, "content": m.content} for m in messages],
            )
        except openai.OpenAIError as exc:
            raise LLMError(f"OpenAI request failed: {exc}") from exc
        text = _ensure_text(response.choices[0].message.content)
        return CompletionResult(text=text, provider=self.name, model=chosen_model)
