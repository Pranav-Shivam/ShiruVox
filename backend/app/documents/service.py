from typing import Optional

import pymupdf

from app.documents.repository import DocumentRepository
from app.documents.schema import DocumentSchema
from app.retrieval.repository import ChunkRepository
from app.retrieval.schema import ChunkSchema
from app.vectorstore.store import VectorStore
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


class DocumentService:
    def __init__(self) -> None:
        self._documents = DocumentRepository()
        self._chunks = ChunkRepository()

    def ingest_pdf(self, client, user_id: str, filename: str, pdf_bytes: bytes) -> DocumentSchema:
        document = self._documents.insert(
            client, DocumentSchema(id=generate_id(), user_id=user_id, title=filename, filename=filename)
        )

        try:
            pages, total_page_count = self._extract_pages(pdf_bytes)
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

    def delete_document(self, client, user_id: str, document_id: str) -> DocumentSchema:
        document = self._documents.get_by_id(client, document_id)
        if document is None or document.user_id != user_id:
            raise not_found("Document not found.")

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

    def _extract_pages(self, pdf_bytes: bytes) -> tuple[list[tuple[int, str]], int]:
        pages = []
        with pymupdf.open(stream=pdf_bytes, filetype="pdf") as doc:
            total_page_count = doc.page_count
            for page_number, page in enumerate(doc, start=1):
                text = page.get_text().strip()
                if text:
                    pages.append((page_number, text))
        return pages, total_page_count
