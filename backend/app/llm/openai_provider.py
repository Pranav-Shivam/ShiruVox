from typing import Optional

from openai import OpenAI

from app.llm.base import ChatMessage, CompletionResult, LLMProvider


class OpenAIProvider(LLMProvider):
    name = "openai"
    default_model = "gpt-4o-mini"

    def __init__(self, api_key: str) -> None:
        self._client = OpenAI(api_key=api_key)

    def complete(self, messages: list[ChatMessage], model: Optional[str] = None) -> CompletionResult:
        chosen_model = model or self.default_model
        response = self._client.chat.completions.create(
            model=chosen_model,
            messages=[{"role": m.role, "content": m.content} for m in messages],
        )
        return CompletionResult(text=response.choices[0].message.content, provider=self.name, model=chosen_model)
