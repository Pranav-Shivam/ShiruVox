from unittest.mock import MagicMock, patch

import pytest

from app.llm.base import ChatMessage
from app.llm.openai_provider import OpenAIProvider
from core.config import get_settings


@pytest.mark.skipif(
    not get_settings().openai_api_key,
    reason="OPENAI_API_KEY not set — set it in backend/.env to run this live test",
)
def test_openai_complete_returns_text():
    provider = OpenAIProvider(api_key=get_settings().openai_api_key)

    result = provider.complete([ChatMessage(role="user", content="Say the word 'pong' and nothing else.")])

    assert result.provider == "openai"
    assert "pong" in result.text.lower()


def test_complete_with_image_sends_vision_content_block():
    with patch("app.llm.openai_provider.OpenAI") as mock_openai_cls:
        mock_client = MagicMock()
        mock_openai_cls.return_value = mock_client
        mock_client.chat.completions.create.return_value.choices = [
            MagicMock(message=MagicMock(content="transcribed text"))
        ]

        provider = OpenAIProvider(api_key="sk-fake")
        result = provider.complete([ChatMessage(role="user", content="OCR this", image=b"\x89PNG\r\n")])

        assert result.text == "transcribed text"
        sent_messages = mock_client.chat.completions.create.call_args.kwargs["messages"]
        content_block = sent_messages[0]["content"]
        assert isinstance(content_block, list)
        assert content_block[1]["type"] == "image_url"
        assert content_block[1]["image_url"]["url"].startswith("data:image/png;base64,")
