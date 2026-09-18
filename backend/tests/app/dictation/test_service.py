# backend/tests/app/dictation/test_service.py
from app.dictation.service import DictationService


def test_clean_text_returns_cleaned_transcript_via_ollama():
    """Real test against a real configured provider - no mocking. Ollama is
    the project's guaranteed-available local provider (see backend/.env
    comments), so the provider is pinned explicitly rather than relying on
    LLM_DEFAULT_PROVIDER (which defaults to "openai" and has no API key
    configured in dev/test)."""
    service = DictationService()
    raw_transcript = "um so i think uh the meeting is like tomorrow at 3 pm i guess"

    cleaned = service.clean_text(raw_transcript, provider_name="ollama")

    assert isinstance(cleaned, str)
    assert cleaned.strip() != ""
