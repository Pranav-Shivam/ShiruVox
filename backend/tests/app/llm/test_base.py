import pytest

from app.llm.base import ChatMessage, CompletionResult, LLMProvider


def test_llm_provider_is_abstract():
    with pytest.raises(TypeError):
        LLMProvider()


def test_chat_message_holds_role_and_content():
    msg = ChatMessage(role="user", content="hello")
    assert msg.role == "user"
    assert msg.content == "hello"


def test_completion_result_holds_text_provider_model():
    result = CompletionResult(text="hi there", provider="ollama", model="qwen3.5:4b")
    assert result.text == "hi there"
    assert result.provider == "ollama"
    assert result.model == "qwen3.5:4b"
