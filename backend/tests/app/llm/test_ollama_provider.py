from app.llm.base import ChatMessage
from app.llm.ollama_provider import OllamaProvider


def test_ollama_complete_returns_text():
    provider = OllamaProvider()

    result = provider.complete([ChatMessage(role="user", content="Reply with exactly one word: pong")])

    assert result.provider == "ollama"
    assert result.model == "qwen3.5:4b"
    assert len(result.text) > 0
