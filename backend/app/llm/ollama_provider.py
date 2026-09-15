from typing import Optional

from ollama import Client

from app.llm.base import ChatMessage, CompletionResult, LLMProvider


class OllamaProvider(LLMProvider):
    name = "ollama"
    default_model = "qwen3.5:4b"

    def __init__(self, host: str = "http://localhost:11434") -> None:
        self._client = Client(host=host)

    def complete(self, messages: list[ChatMessage], model: Optional[str] = None) -> CompletionResult:
        chosen_model = model or self.default_model
        response = self._client.chat(
            model=chosen_model,
            messages=[{"role": m.role, "content": m.content} for m in messages],
        )
        return CompletionResult(text=response.message.content, provider=self.name, model=chosen_model)
