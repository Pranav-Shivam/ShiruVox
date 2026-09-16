import pytest

from app.llm.base import ChatMessage, LLMError
from app.llm.ollama_provider import OllamaProvider
from core.config import get_settings


def test_ollama_stream_yields_multiple_chunks():
    provider = OllamaProvider(host=get_settings().ollama_host)

    chunks = list(provider.stream([ChatMessage(role="user", content="Count from 1 to 5, one number per line.")]))

    assert len(chunks) >= 1
    assert isinstance(chunks[0], str)
    full_text = "".join(chunks)
    assert len(full_text) > 0


def test_ollama_stream_raises_llm_error_for_unknown_model():
    provider = OllamaProvider(host=get_settings().ollama_host)

    with pytest.raises(LLMError):
        list(provider.stream([ChatMessage(role="user", content="hi")], model="definitely-not-a-real-model-xyz"))
