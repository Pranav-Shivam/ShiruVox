from typing import Optional

from google import genai

from app.llm.base import ChatMessage, CompletionResult, LLMProvider


class GeminiProvider(LLMProvider):
    name = "gemini"
    default_model = "gemini-2.5-flash"

    def __init__(self, api_key: str) -> None:
        self._client = genai.Client(api_key=api_key)

    def complete(self, messages: list[ChatMessage], model: Optional[str] = None) -> CompletionResult:
        chosen_model = model or self.default_model
        prompt = "\n\n".join(f"{m.role}: {m.content}" for m in messages)
        response = self._client.models.generate_content(model=chosen_model, contents=prompt)
        return CompletionResult(text=response.text, provider=self.name, model=chosen_model)
