import os

import pytest

from app.llm.base import ChatMessage
from app.llm.gemini_provider import GeminiProvider

pytestmark = pytest.mark.skipif(
    not os.environ.get("GEMINI_API_KEY"),
    reason="GEMINI_API_KEY not set — set it in backend/.env to run this live test",
)


def test_gemini_complete_returns_text():
    provider = GeminiProvider(api_key=os.environ["GEMINI_API_KEY"])

    result = provider.complete([ChatMessage(role="user", content="Say the word 'pong' and nothing else.")])

    assert result.provider == "gemini"
    assert "pong" in result.text.lower()
