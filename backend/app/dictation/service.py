from typing import Optional

from app.llm.base import ChatMessage
from app.llm.registry import get_provider
from core.config import get_settings

_PROMPT = (
    "Clean up the following raw speech-to-text transcript. Fix grammar, punctuation, "
    "and capitalization, and remove filler words (um, uh, like) and false starts. "
    "Preserve the speaker's meaning and wording as closely as possible - do not summarize, "
    "rephrase ideas, or add any commentary. Respond with only the cleaned text, nothing else.\n\n"
    "Transcript:\n{text}"
)


class DictationService:
    """Stateless wrapper around the LLM registry: cleans up a raw dictation
    transcript (captured client-side via the browser's Web Speech API) into
    well-punctuated text. Nothing here is persisted - there is no repository
    layer for this module, matching the pattern of a single one-shot LLM call
    (see app.study.service.StudyService.get_or_generate for the same shape,
    minus the caching)."""

    def clean_text(self, text: str, provider_name: Optional[str] = None, model: Optional[str] = None) -> str:
        provider_name = provider_name or get_settings().llm_default_provider
        provider = get_provider(provider_name)
        completion = provider.complete(
            [ChatMessage(role="user", content=_PROMPT.format(text=text))], model=model
        )
        return completion.text.strip()
