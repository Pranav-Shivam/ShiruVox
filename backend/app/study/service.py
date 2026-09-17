import re
from typing import Optional

from app.llm.base import ChatMessage
from app.llm.registry import get_provider
from app.retrieval.repository import ChunkRepository
from app.study.repository import PageSummaryRepository
from app.study.schema import PageSummarySchema
from core.utils.id import generate_id

_PROMPT = (
    "Explain the following page in plain language for a student, then list its key terms.\n"
    "Respond in exactly this format:\n"
    "EXPLANATION:\n<your explanation>\n"
    "KEY_TERMS:\n<comma-separated key terms>\n\n"
    "Page text:\n{page_text}"
)

_KEY_TERMS_MARKER = re.compile(r"KEY_TERMS:", re.IGNORECASE)


def _parse_completion(text: str) -> tuple[str, str]:
    match = _KEY_TERMS_MARKER.search(text)
    if match is None:
        return text.replace("EXPLANATION:", "").strip(), ""
    explanation_part, key_terms_part = text[: match.start()], text[match.end():]
    return explanation_part.replace("EXPLANATION:", "").strip(), key_terms_part.strip()


class StudyService:
    def __init__(self) -> None:
        self._summaries = PageSummaryRepository()
        self._chunks = ChunkRepository()

    def get_or_generate(
        self, client, document_id: str, page_number: int, provider_name: str = "ollama"
    ) -> Optional[PageSummarySchema]:
        cached = self._summaries.get(client, document_id, page_number)
        if cached is not None:
            return cached

        _, rows = client.fetch(
            "SELECT id FROM public.shiruvox_chunks WHERE source_type='document' AND source_id=%s AND page_number=%s AND deleted_at IS NULL",
            [document_id, page_number],
        )
        if not rows:
            return None
        chunks = self._chunks.get_by_ids(client, [rows[0][0]])
        page_text = chunks[0].text

        provider = get_provider(provider_name)
        completion = provider.complete([ChatMessage(role="user", content=_PROMPT.format(page_text=page_text))])
        explanation, key_terms = _parse_completion(completion.text)

        return self._summaries.insert(
            client, PageSummarySchema(id=generate_id(), document_id=document_id, page_number=page_number,
                                        explanation=explanation, key_terms=key_terms)
        )
