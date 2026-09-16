import pytest

from app.llm.base import ChatMessage
from app.llm.gemini_provider import GeminiProvider
from core.config import get_settings

pytestmark = pytest.mark.skipif(
    not get_settings().gemini_api_key,
    reason="GEMINI_API_KEY not set — set it in backend/.env to run this live test",
)


def test_gemini_complete_returns_text():
    provider = GeminiProvider(api_key=get_settings().gemini_api_key)

    result = provider.complete([ChatMessage(role="user", content="Say the word 'pong' and nothing else.")])

    assert result.provider == "gemini"
    assert "pong" in result.text.lower()
