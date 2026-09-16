import pytest

from app.llm.base import ChatMessage
from app.llm.openai_provider import OpenAIProvider
from core.config import get_settings

pytestmark = pytest.mark.skipif(
    not get_settings().openai_api_key,
    reason="OPENAI_API_KEY not set — set it in backend/.env to run this live test",
)


def test_openai_complete_returns_text():
    provider = OpenAIProvider(api_key=get_settings().openai_api_key)

    result = provider.complete([ChatMessage(role="user", content="Say the word 'pong' and nothing else.")])

    assert result.provider == "openai"
    assert "pong" in result.text.lower()
