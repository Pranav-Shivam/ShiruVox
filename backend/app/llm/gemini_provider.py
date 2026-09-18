from typing import Iterator, Optional

from google import genai
from google.genai import errors as genai_errors

from app.llm.base import ChatMessage, CompletionResult, LLMError, LLMProvider, _ensure_stream_yielded, _ensure_text
from core.config import get_settings


class GeminiProvider(LLMProvider):
    name = "gemini"

    def __init__(self, api_key: str) -> None:
        self._client = genai.Client(api_key=api_key)
        self.default_model = get_settings().llm_gemini_default_model

    @staticmethod
    def _to_gemini_contents(messages: list["ChatMessage"]):
        from google.genai import types
        parts = []
        for m in messages:
            parts.append(f"{m.role}: {m.content}")
            if m.image is not None:
                parts.append(types.Part.from_bytes(data=m.image, mime_type="image/png"))
        return parts

    def complete(self, messages: list[ChatMessage], model: Optional[str] = None) -> CompletionResult:
        chosen_model = model or self.default_model
        prompt = self._to_gemini_contents(messages)
        try:
            response = self._client.models.generate_content(model=chosen_model, contents=prompt)
        except genai_errors.APIError as exc:
            raise LLMError(f"Gemini request failed: {exc}") from exc
        text = _ensure_text(response.text)
        return CompletionResult(text=text, provider=self.name, model=chosen_model)

    def stream(self, messages: list[ChatMessage], model: Optional[str] = None) -> Iterator[str]:
        chosen_model = model or self.default_model
        prompt = self._to_gemini_contents(messages)
        yielded = False
        try:
            for chunk in self._client.models.generate_content_stream(model=chosen_model, contents=prompt):
                if chunk.text:
                    yielded = True
                    yield chunk.text
        except genai_errors.APIError as exc:
            raise LLMError(f"Gemini streaming request failed: {exc}") from exc
        _ensure_stream_yielded(yielded)
