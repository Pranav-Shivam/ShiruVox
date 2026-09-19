from pathlib import Path
from typing import Optional

import pymupdf

from app.documents.repository import DocumentRepository
from app.documents.schema import DocumentSchema
from app.llm.base import ChatMessage
from app.llm.registry import get_provider
from app.ocr.client import OcrServiceError, PaddleOcrClient
from app.ocr.selection import select_ocr_engine
from app.retrieval.repository import ChunkRepository
from app.retrieval.schema import ChunkSchema
from app.vectorstore.store import VectorStore
from core.config.settings import get_settings
from core.utils.api_status_mapping import not_found
from core.utils.id import generate_id
from core.utils.tables import (
    CHUNKS_TABLE,
    CONVERSATIONS_TABLE,
    DOCUMENT_TAGS_TABLE,
    MESSAGES_TABLE,
    NOTES_TABLE,
    PAGE_SUMMARIES_TABLE,
)

_OCR_PROMPT = (
    "Transcribe this document page completely and exactly as written. Include "
    "all text, mathematical notation (using LaTeX where applicable), and "
    "pseudocode. Describe diagrams and figures in [brackets] at the point they "
    "appear. Ignore watermarks. Output only the transcription, no commentary."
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

        storage_dir = Path(get_settings().document_storage_dir)
        storage_path = storage_dir / f"{document.id}.pdf"
        try:
            storage_dir.mkdir(parents=True, exist_ok=True)
            storage_path.write_bytes(pdf_bytes)
        except Exception:
            self._documents.update_status(client, document.id, "failed")
            return self._documents.get_by_id(client, document.id)

        self._documents.update_storage_path(client, document.id, str(storage_path))
        document = self._documents.get_by_id(client, document.id)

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
        try:
            pages, total_page_count = self._extract_pages(pdf_bytes, provider_name=provider_name, api_key=api_key)
        except Exception:
            self._documents.update_status(client, document.id, "failed")
            return self._documents.get_by_id(client, document.id)

        if not pages:
            # No extractable text at all (e.g. a scanned/image-only PDF) is a
            # failed ingestion, not a silent "ready" with 0 findable chunks.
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
            VectorStore(source_id=f"document_{document.id}").add(
                ids=chunk_ids, documents=chunk_texts, metadatas=chunk_metadatas
            )
        except Exception:
            self._cleanup_orphaned_chunks(client, document.id, chunk_ids)
            self._documents.update_status(client, document.id, "failed")
            return self._documents.get_by_id(client, document.id)

        self._documents.update_status(client, document.id, "ready", page_count=total_page_count)
        return self._documents.get_by_id(client, document.id)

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
    ) -> tuple[list[tuple[int, str]], int]:
        with pymupdf.open(stream=pdf_bytes, filetype="pdf") as doc:
            total_page_count = doc.page_count
            text_pages: list[tuple[int, str]] = []
            image_only_page_numbers: list[int] = []
            page_images: dict[int, bytes] = {}
            for page_number, page in enumerate(doc, start=1):
                text = page.get_text().strip()
                if text:
                    text_pages.append((page_number, text))
                else:
                    image_only_page_numbers.append(page_number)
                    page_images[page_number] = page.get_pixmap(dpi=150).tobytes("png")

            if image_only_page_numbers:
                ocr_texts = self._transcribe_image_only_pages(
                    [page_images[n] for n in image_only_page_numbers], provider_name=provider_name, api_key=api_key,
                )
                for page_number, ocr_text in zip(image_only_page_numbers, ocr_texts):
                    if ocr_text:
                        text_pages.append((page_number, ocr_text))

            pages = sorted(text_pages, key=lambda p: p[0])
        return pages, total_page_count

    def _transcribe_image_only_pages(
        self, page_images: list[bytes], provider_name: Optional[str] = None, api_key: Optional[str] = None,
    ) -> list[str]:
        """Returns one transcription string per input image, in the same order.
        A page whose transcription fails contributes an empty string (that page
        stays untextable, matching today's per-page tolerance) rather than
        failing the whole document."""
        engine = select_ocr_engine()
        if engine == "paddleocr_vl":
            try:
                combined = PaddleOcrClient().transcribe_pages(page_images)
                # PaddleOCR-VL's multi-image response is one combined transcription;
                # this app stores per-page text, so split is not attempted here --
                # store the combined text against the first image-only page and
                # leave the rest empty rather than guess at a split boundary.
                return [combined] + [""] * (len(page_images) - 1)
            except OcrServiceError:
                return [""] * len(page_images)

        # vision_llm fallback: one call per page (Ollama route intentionally
        # excluded -- NotSupportedError there means the page stays empty).
        # Honor the session's chosen provider when present -- the key must
        # never be sent to a provider the user didn't choose (see C1) -- and
        # fall back to the server default only when no session provider was
        # supplied.
        settings = get_settings()
        provider_name = provider_name or settings.llm_default_provider
        results = []
        for image_bytes in page_images:
            try:
                provider = get_provider(provider_name, api_key=api_key)
                completion = provider.complete(
                    [ChatMessage(role="user", content=_OCR_PROMPT, image=image_bytes)]
                )
                results.append(completion.text)
            except Exception:
                results.append("")
        return results
