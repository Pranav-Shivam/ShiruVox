from concurrent.futures import ThreadPoolExecutor
from typing import Optional

from app.llm.base import ChatMessage
from app.llm.registry import get_provider
from app.retrieval.repository import ChunkRepository
from app.study.repository import PageSummaryRepository
from app.study.schema import PageSummarySchema
from app.voice.json_utils import parse_json_loosely
from core.config.settings import get_settings
from core.logging import get_logger
from core.utils.id import generate_id

log = get_logger(__name__)

STUDY_MAX_CONCURRENCY = 3

_EXPLAIN_PROMPT = (
    "You are writing study notes for one page of a document, for a student.\n"
    "Given the page's extracted text below, respond with ONLY a JSON object "
    "(no prose, no markdown code fences) with exactly these two keys:\n"
    '{{"explained_simple": "<a plain-language explanation of this page for a '
    'beginner, using an analogy where it helps; if the page has a worked '
    'numeric example, explain why the numbers came out that way, not just '
    'what they are>", "key_terms": "<comma-separated key terms from this page>"}}\n\n'
    "Page text:\n{page_text}"
)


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

        page_text = self._get_chunk_text(client, document_id, page_number)
        if page_text is None:
            return None

        return self._generate(client, document_id, page_number, page_text, provider_name, api_key)

    def generate_for_pages(
        self, client, document_id: str, pages: list[tuple[int, str]],
        provider_name: Optional[str] = None, api_key: Optional[str] = None,
    ) -> None:
        """Eagerly generates study notes for every (page_number, page_text) pair,
        concurrently, at ingestion time -- so opening the Study tab later is a
        pure cache read with no LLM call. A page whose generation fails is
        skipped (logged, not raised): get_or_generate covers it lazily on that
        page's first Study-tab view."""
        if not pages:
            return

        def generate_one(page_number: int, page_text: str) -> None:
            try:
                self._generate(client, document_id, page_number, page_text, provider_name, api_key)
            except Exception:
                log.warning("Study notes generation failed for document {} page {}", document_id, page_number)

        with ThreadPoolExecutor(max_workers=min(STUDY_MAX_CONCURRENCY, len(pages))) as pool:
            list(pool.map(lambda p: generate_one(*p), pages))

    def _get_chunk_text(self, client, document_id: str, page_number: int) -> Optional[str]:
        _, rows = client.fetch(
            "SELECT id FROM public.shiruvox_chunks WHERE source_type='document' AND source_id=%s "
            "AND page_number=%s AND deleted_at IS NULL",
            [document_id, page_number],
        )
        if not rows:
            return None
        return self._chunks.get_by_ids(client, [rows[0][0]])[0].text

    def _generate(
        self, client, document_id: str, page_number: int, page_text: str,
        provider_name: Optional[str], api_key: Optional[str],
    ) -> PageSummarySchema:
        provider_name = provider_name or get_settings().llm_default_provider
        provider = get_provider(provider_name, api_key=api_key)
        completion = provider.complete([ChatMessage(role="user", content=_EXPLAIN_PROMPT.format(page_text=page_text))])
        parsed = parse_json_loosely(completion.text) or {}

        return self._summaries.insert(
            client, PageSummarySchema(
                id=generate_id(), document_id=document_id, page_number=page_number,
                extracted_info=page_text, explained_simple=parsed.get("explained_simple") or "",
                key_terms=parsed.get("key_terms") or "",
            )
        )
