import pytest

from app.llm.base import ChatMessage
from app.llm.anthropic_provider import AnthropicProvider
from core.config import get_settings

pytestmark = pytest.mark.skipif(
    not get_settings().anthropic_api_key,
    reason="ANTHROPIC_API_KEY not set — set it in backend/.env to run this live test",
)


def test_anthropic_complete_returns_text():
    provider = AnthropicProvider(api_key=get_settings().anthropic_api_key)

    result = provider.complete([ChatMessage(role="user", content="Say the word 'pong' and nothing else.")])

    assert result.provider == "anthropic"
    assert "pong" in result.text.lower()


def test_anthropic_complete_uses_system_message():
    provider = AnthropicProvider(api_key=get_settings().anthropic_api_key)

    result = provider.complete([
        ChatMessage(role="system", content="You only ever respond with the single word: banana."),
        ChatMessage(role="user", content="What is your favorite fruit?"),
    ])

    assert "banana" in result.text.lower()
