import os

import pytest

from app.llm.base import ChatMessage
from app.llm.openai_provider import OpenAIProvider

pytestmark = pytest.mark.skipif(
    not os.environ.get("OPENAI_API_KEY"),
    reason="OPENAI_API_KEY not set — set it in backend/.env to run this live test",
)


def test_openai_complete_returns_text():
    provider = OpenAIProvider(api_key=os.environ["OPENAI_API_KEY"])

    result = provider.complete([ChatMessage(role="user", content="Say the word 'pong' and nothing else.")])

    assert result.provider == "openai"
    assert "pong" in result.text.lower()
