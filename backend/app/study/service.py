from typing import Optional

from app.llm.base import ChatMessage
from app.llm.explanation_format import parse_explanation_completion
from app.llm.registry import get_provider
from app.retrieval.repository import ChunkRepository
from app.study.repository import PageSummaryRepository
from app.study.schema import PageSummarySchema
from core.config.settings import get_settings
from core.utils.id import generate_id

_PROMPT = (
    "Explain the following page in plain language for a student, then list its key terms.\n"
    "Respond in exactly this format:\n"
    "EXPLANATION:\n<your explanation>\n"
    "KEY_TERMS:\n<comma-separated key terms>\n\n"
    "Page text:\n{page_text}"
)

# Backward-compat alias: this used to be a module-private function here; it now
# lives in app.llm.explanation_format so app.youtube.service can share it too.
_parse_completion = parse_explanation_completion


class StudyService:
    def __init__(self) -> None:
        self._summaries = PageSummaryRepository()
        self._chunks = ChunkRepository()

    def get_or_generate(
        self, client, document_id: str, page_number: int, provider_name: Optional[str] = None,
        api_key: Optional[str] = None,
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

        provider_name = provider_name or get_settings().llm_default_provider
        provider = get_provider(provider_name, api_key=api_key)
        completion = provider.complete([ChatMessage(role="user", content=_PROMPT.format(page_text=page_text))])
        explanation, key_terms = parse_explanation_completion(completion.text)

        return self._summaries.insert(
            client, PageSummarySchema(id=generate_id(), document_id=document_id, page_number=page_number,
                                        explanation=explanation, key_terms=key_terms)
        )
