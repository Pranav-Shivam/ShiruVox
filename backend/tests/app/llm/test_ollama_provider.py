import pytest

from app.llm.base import ChatMessage, NotSupportedError
from app.llm.ollama_provider import OllamaProvider


def test_ollama_complete_returns_text():
    provider = OllamaProvider()

    result = provider.complete([ChatMessage(role="user", content="Reply with exactly one word: pong")])

    assert result.provider == "ollama"
    assert result.model == "qwen3.5:4b"
    assert len(result.text) > 0


def test_complete_with_image_raises_not_supported():
    provider = OllamaProvider(host="http://localhost:11434")
    with pytest.raises(NotSupportedError):
        provider.complete([ChatMessage(role="user", content="OCR this", image=b"\x89PNG\r\n")])
