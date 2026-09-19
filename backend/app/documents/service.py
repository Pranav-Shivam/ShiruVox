import io
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Optional

import pypdfium2 as pdfium

from app.documents.repository import DocumentRepository
from app.documents.schema import DocumentSchema
from app.llm.base import ChatMessage
from app.llm.registry import get_provider
from app.ocr.client import OcrServiceError, PaddleOcrClient
from app.ocr.selection import select_ocr_engine
from app.retrieval.repository import ChunkRepository
from app.retrieval.schema import ChunkSchema
from app.study.repository import PageSummaryRepository
from app.study.schema import PageSummarySchema
from app.study.service import StudyService
from app.vectorstore.store import VectorStore
from app.voice.json_utils import parse_json_loosely
from core.config.settings import get_settings
from core.logging import get_logger
from core.utils.api_status_mapping import not_found
from core.utils.id import generate_id
from core.utils.pdf_extractor import PDFExtractor
from core.utils.tables import (
    CHUNKS_TABLE,
    CONVERSATIONS_TABLE,
    DOCUMENT_TAGS_TABLE,
    MESSAGES_TABLE,
    NOTES_TABLE,
    PAGE_SUMMARIES_TABLE,
)

# Tie-break order when multiple text extractors return a page's max
# character count (see _pick_best_text): pdfplumber's word/line clustering
# is generally the most reading-order-faithful of the three.
_EXTRACTOR_PRIORITY = ("pdfplumber", "pdfminer.six", "pypdfium2")
_PAGE_RENDER_SCALE = 150 / 72  # matches the previous PyMuPDF dpi=150

log = get_logger(__name__)

OCR_MAX_CONCURRENCY = 3

_VISION_STUDY_PROMPT = (
    "This image is one page of a document. Respond with ONLY a JSON object "
    "(no prose, no markdown code fences) with exactly these three keys:\n"
    '{"extracted_info": "<transcribe this page completely and exactly as written -- '
    "all text, mathematical notation as LaTeX, tables as markdown tables, pseudocode "
    "in fenced code blocks, and any flowchart/tree/state diagram as a mermaid fenced "
    "code block. Describe other diagrams/figures in [brackets] at the point they "
    'appear. Ignore watermarks. Don\'t skip or round numbers in worked examples.>", '
    '"explained_simple": "<a plain-language explanation of this page for a beginner, '
    "using an analogy where it helps; if there's a worked numeric example, explain "
    'why the numbers came out that way, not just what they are>", '
    '"key_terms": "<comma-separated key terms from this page>"}'
)


class DocumentStorageMissingError(Exception):
    """Raised when a document has no PDF saved on disk (it was uploaded before
    file storage existed) and a refresh is requested -- there is nothing to
    re-process it from."""


class DocumentService:
    def __init__(self) -> None:
        self._documents = DocumentRepository()
        self._chunks = ChunkRepository()

    def ingest_pdf(
        self, client, user_id: str, filename: str, pdf_bytes: bytes,
        provider_name: Optional[str] = None, api_key: Optional[str] = None,
    ) -> DocumentSchema:
        document = self._documents.insert(
            client, DocumentSchema(id=generate_id(), user_id=user_id, title=filename, filename=filename)
        )
        log.info(
            "Upload started: document={} filename={!r} bytes={} provider={}",
            document.id, filename, len(pdf_bytes), provider_name or "server-default",
        )

        storage_dir = Path(get_settings().document_storage_dir)
        storage_path = storage_dir / f"{document.id}.pdf"
        try:
            storage_dir.mkdir(parents=True, exist_ok=True)
            storage_path.write_bytes(pdf_bytes)
        except Exception:
            log.exception("Failed to save uploaded PDF for document {}", document.id)
            self._documents.update_status(client, document.id, "failed")
            return self._documents.get_by_id(client, document.id)

        self._documents.update_storage_path(client, document.id, str(storage_path))
        document = self._documents.get_by_id(client, document.id)
        log.info("Saved PDF to {} for document {}", storage_path, document.id)

        return self._process_and_index(client, document, pdf_bytes, provider_name=provider_name, api_key=api_key)

    def refresh_document(
        self, client, user_id: str, document_id: str,
        provider_name: Optional[str] = None, api_key: Optional[str] = None,
    ) -> DocumentSchema:
        document = self._documents.get_by_id(client, document_id)
        if document is None or document.user_id != user_id:
            raise not_found("Document not found.")

        if not document.storage_path or not Path(document.storage_path).exists():
            raise DocumentStorageMissingError(
                "This document was uploaded before file storage existed, so its original PDF "
                "was never saved and can't be re-processed. Please re-upload it to enable refresh."
            )

        pdf_bytes = Path(document.storage_path).read_bytes()

        # Study cache (page summaries) is derived from page content, which can
        # change on re-extraction, so it must be invalidated. Notes, tags, and
        # conversations are user-authored/independent of content and must survive.
        self._delete_chunks(client, document_id)
        client.execute(f"DELETE FROM {PAGE_SUMMARIES_TABLE} WHERE document_id=%s", [document_id])

        self._documents.update_status(client, document_id, "processing")
        document = self._documents.get_by_id(client, document_id)

        return self._process_and_index(client, document, pdf_bytes, provider_name=provider_name, api_key=api_key)

    def delete_document(self, client, user_id: str, document_id: str) -> DocumentSchema:
        document = self._documents.get_by_id(client, document_id)
        if document is None or document.user_id != user_id:
            raise not_found("Document not found.")

        self._delete_chunks(client, document_id)

        client.execute(f"DELETE FROM {DOCUMENT_TAGS_TABLE} WHERE document_id=%s", [document_id])

        _, conversation_rows = client.fetch(
            f"SELECT id FROM {CONVERSATIONS_TABLE} WHERE source_type='document' AND source_id=%s",
            [document_id],
        )
        for (conversation_id,) in conversation_rows:
            client.execute(f"DELETE FROM {MESSAGES_TABLE} WHERE conversation_id=%s", [conversation_id])
        client.execute(
            f"DELETE FROM {CONVERSATIONS_TABLE} WHERE source_type='document' AND source_id=%s", [document_id]
        )

        client.execute(f"DELETE FROM {NOTES_TABLE} WHERE source_type='document' AND source_id=%s", [document_id])
        client.execute(f"DELETE FROM {PAGE_SUMMARIES_TABLE} WHERE document_id=%s", [document_id])

        self._documents.soft_delete(client, document_id)
        return document

    def _process_and_index(
        self, client, document: DocumentSchema, pdf_bytes: bytes,
        provider_name: Optional[str] = None, api_key: Optional[str] = None,
    ) -> DocumentSchema:
        log.info("Extracting pages for document {}", document.id)
        try:
            pages, total_page_count, vision_study_content = self._extract_pages(
                pdf_bytes, provider_name=provider_name, api_key=api_key
            )
        except Exception:
            log.exception("Page extraction failed for document {}", document.id)
            self._documents.update_status(client, document.id, "failed")
            return self._documents.get_by_id(client, document.id)

        log.info(
            "Extracted {} of {} pages with usable text for document {}",
            len(pages), total_page_count, document.id,
        )

        if not pages:
            # No extractable text at all (e.g. a scanned/image-only PDF) is a
            # failed ingestion, not a silent "ready" with 0 findable chunks.
            log.warning("Document {} has no extractable text on any page", document.id)
            self._documents.update_status(client, document.id, "failed")
            return self._documents.get_by_id(client, document.id)

        chunk_ids: list[str] = []
        try:
            chunks = []
            chunk_texts, chunk_metadatas = [], []
            for position, (page_number, text) in enumerate(pages):
                chunk = ChunkSchema(
                    id=generate_id(), source_type="document", source_id=document.id,
                    position=position, page_number=page_number, text=text,
                )
                chunks.append(chunk)
                chunk_ids.append(chunk.id)
                chunk_texts.append(text)
                chunk_metadatas.append({"page_number": page_number})

            self._chunks.insert_many(client, chunks)
            log.info(
                "Inserted {} chunks; embedding with provider={} model={}",
                len(chunks), get_settings().embedding_provider, get_settings().embedding_openai_model,
            )
            VectorStore(source_id=f"document_{document.id}").add(
                ids=chunk_ids, documents=chunk_texts, metadatas=chunk_metadatas
            )
        except Exception:
            log.exception("Chunk indexing failed for document {}", document.id)
            self._cleanup_orphaned_chunks(client, document.id, chunk_ids)
            self._documents.update_status(client, document.id, "failed")
            return self._documents.get_by_id(client, document.id)

        log.info("Document {} ready with {} pages, {} chunks", document.id, total_page_count, len(chunks))
        self._documents.update_status(client, document.id, "ready", page_count=total_page_count)

        self._generate_study_content(client, document.id, pages, vision_study_content, provider_name, api_key)

        return self._documents.get_by_id(client, document.id)

    def _generate_study_content(
        self, client, document_id: str, pages: list[tuple[int, str]], vision_study_content: dict[int, dict],
        provider_name: Optional[str], api_key: Optional[str],
    ) -> None:
        """Eagerly generates Study-tab notes for every page right after ingestion,
        so opening the Study tab later never waits on an LLM call. Best-effort:
        any failure here is logged, never turns a "ready" document back to
        "failed" -- StudyService.get_or_generate covers any gaps lazily."""
        try:
            summaries = PageSummaryRepository()
            for page_number, content in vision_study_content.items():
                summaries.insert(client, PageSummarySchema(
                    id=generate_id(), document_id=document_id, page_number=page_number,
                    extracted_info=content["extracted_info"], explained_simple=content["explained_simple"],
                    key_terms=content["key_terms"],
                ))

            text_only_pages = [(n, text) for n, text in pages if n not in vision_study_content]
            StudyService().generate_for_pages(client, document_id, text_only_pages, provider_name, api_key)
        except Exception:
            log.warning("Study content generation failed for document {}", document_id)

    def _delete_chunks(self, client, document_id: str) -> None:
        cols, rows = client.fetch(
            f"SELECT id FROM {CHUNKS_TABLE} WHERE source_type='document' AND source_id=%s",
            [document_id],
        )
        chunk_ids = [row[0] for row in rows]
        client.execute(f"DELETE FROM {CHUNKS_TABLE} WHERE source_type='document' AND source_id=%s", [document_id])
        if chunk_ids:
            try:
                VectorStore(source_id=f"document_{document_id}").delete(ids=chunk_ids)
            except Exception:
                pass

    def _cleanup_orphaned_chunks(self, client, document_id: str, chunk_ids: Optional[list[str]] = None) -> None:
        try:
            client.execute(
                "DELETE FROM public.shiruvox_chunks WHERE source_type='document' AND source_id=%s",
                [document_id],
            )
        except Exception:
            pass
        if chunk_ids:
            try:
                VectorStore(source_id=f"document_{document_id}").delete(ids=chunk_ids)
            except Exception:
                pass

    def _extract_pages(
        self, pdf_bytes: bytes, provider_name: Optional[str] = None, api_key: Optional[str] = None,
    ) -> tuple[list[tuple[int, str]], int, dict[int, dict]]:
        """Returns (pages, total_page_count, vision_study_content).

        vision_study_content holds {page_number: {"explained_simple", "key_terms"}}
        for image-only pages -- their single vision call already produced full
        study notes alongside the transcription, so _process_and_index stores
        those directly instead of running the text-only explain call again."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            pdf_path = Path(tmp_dir) / "document.pdf"
            pdf_path.write_bytes(pdf_bytes)

            result = PDFExtractor(str(pdf_path)).extract()
            total_page_count = result["page_count_total"]

            text_pages: list[tuple[int, str]] = []
            image_only_page_numbers: list[int] = []
            page_images: dict[int, bytes] = {}
            vision_study_content: dict[int, dict] = {}

            pdfium_doc = pdfium.PdfDocument(str(pdf_path))
            try:
                for page in result["pages"]:
                    page_number = page["page_number"]
                    if page["status"] == "extracted":
                        text = self._pick_best_text(page["text_by_extractor"], page["char_counts"])
                        if text:
                            text_pages.append((page_number, text))
                            continue
                    image_only_page_numbers.append(page_number)
                    page_images[page_number] = self._render_page_png(pdfium_doc, page_number)

                if image_only_page_numbers:
                    log.info(
                        "{} image-only pages need OCR: {}", len(image_only_page_numbers), image_only_page_numbers,
                    )
                    ocr_results = self._transcribe_image_only_pages(
                        [page_images[n] for n in image_only_page_numbers], provider_name=provider_name, api_key=api_key,
                    )
                    for page_number, ocr_result in zip(image_only_page_numbers, ocr_results):
                        if ocr_result:
                            text_pages.append((page_number, ocr_result["extracted_info"]))
                            vision_study_content[page_number] = ocr_result
                        else:
                            log.warning("Page {} produced no OCR text and stays untextable", page_number)
            finally:
                pdfium_doc.close()

            pages = sorted(text_pages, key=lambda p: p[0])
        return pages, total_page_count, vision_study_content

    @staticmethod
    def _pick_best_text(text_by_extractor: dict, char_counts: dict) -> str:
        """PDFExtractor deliberately keeps every extractor's raw output without
        picking one -- this service needs a single text string per page, so pick
        the longest, tie-broken by _EXTRACTOR_PRIORITY."""
        max_chars = max(char_counts.values(), default=0)
        tied = {name for name, count in char_counts.items() if count == max_chars}
        for name in _EXTRACTOR_PRIORITY:
            if name in tied:
                return text_by_extractor[name]
        return ""

    @staticmethod
    def _render_page_png(pdfium_doc: "pdfium.PdfDocument", page_number: int) -> bytes:
        bitmap = pdfium_doc[page_number - 1].render(scale=_PAGE_RENDER_SCALE)
        buf = io.BytesIO()
        bitmap.to_pil().save(buf, format="PNG")
        return buf.getvalue()

    def render_page_image(self, document: DocumentSchema, page_number: int) -> bytes:
        """Renders the given 1-indexed page of the document's stored original PDF
        as a PNG, on demand. Raises DocumentStorageMissingError if the PDF was
        never saved to disk, or ValueError if page_number is out of range."""
        if not document.storage_path or not Path(document.storage_path).exists():
            raise DocumentStorageMissingError(
                "This document's original PDF was never saved and can't be rendered."
            )
        pdfium_doc = pdfium.PdfDocument(document.storage_path)
        try:
            if page_number < 1 or page_number > len(pdfium_doc):
                raise ValueError(f"Page {page_number} is out of range for this document.")
            return self._render_page_png(pdfium_doc, page_number)
        finally:
            pdfium_doc.close()

    def _transcribe_image_only_pages(
        self, page_images: list[bytes], provider_name: Optional[str] = None, api_key: Optional[str] = None,
    ) -> list[Optional[dict]]:
        """Returns one dict per input image, in the same order: {"extracted_info",
        "explained_simple", "key_terms"} on success, or None on failure (that page
        stays untextable, matching today's per-page tolerance) rather than
        failing the whole document."""
        engine = select_ocr_engine()
        log.info("OCR engine selected: {} ({} page(s))", engine, len(page_images))
        if engine == "paddleocr_vl":
            try:
                combined = PaddleOcrClient().transcribe_pages(page_images)
                # PaddleOCR-VL's multi-image response is one combined transcription
                # with no study notes -- this app stores per-page text, so split is
                # not attempted here; store the combined text against the first
                # image-only page (Study notes for it fall back to the lazy path)
                # and leave the rest empty rather than guess at a split boundary.
                first = {"extracted_info": combined, "explained_simple": "", "key_terms": ""}
                return [first] + [None] * (len(page_images) - 1)
            except OcrServiceError as exc:
                log.warning("PaddleOCR-VL transcription failed: {}", exc)
                return [None] * len(page_images)

        # vision_llm fallback: one call per page (Ollama route intentionally
        # excluded -- NotSupportedError there means the page stays empty).
        # Honor the session's chosen provider when present -- the key must
        # never be sent to a provider the user didn't choose (see C1) -- and
        # fall back to the server default only when no session provider was
        # supplied.
        settings = get_settings()
        provider_name = provider_name or settings.llm_default_provider
        provider = get_provider(provider_name, api_key=api_key)

        def transcribe_one(index: int, image_bytes: bytes) -> Optional[dict]:
            started = time.monotonic()
            try:
                completion = provider.complete(
                    [ChatMessage(role="user", content=_VISION_STUDY_PROMPT, image=image_bytes)]
                )
                parsed = parse_json_loosely(completion.text) or {}
                extracted_info = parsed.get("extracted_info") or ""
                if not extracted_info:
                    raise ValueError("Response had no extracted_info.")
                log.info(
                    "OCR page {}/{} transcribed via {} in {:.1f}s ({} chars)",
                    index + 1, len(page_images), provider_name, time.monotonic() - started, len(extracted_info),
                )
                return {
                    "extracted_info": extracted_info,
                    "explained_simple": parsed.get("explained_simple") or "",
                    "key_terms": parsed.get("key_terms") or "",
                }
            except Exception:
                log.warning(
                    "OCR transcription failed for image-only page {}/{} (provider={}) after {:.1f}s",
                    index + 1, len(page_images), provider_name, time.monotonic() - started,
                )
                return None

        with ThreadPoolExecutor(max_workers=min(OCR_MAX_CONCURRENCY, len(page_images))) as pool:
            results = list(pool.map(lambda args: transcribe_one(*args), enumerate(page_images)))
        return results
