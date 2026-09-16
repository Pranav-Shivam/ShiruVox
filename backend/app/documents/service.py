import pymupdf

from app.documents.repository import DocumentRepository
from app.documents.schema import DocumentSchema
from app.retrieval.repository import ChunkRepository
from app.retrieval.schema import ChunkSchema
from app.vectorstore.store import VectorStore
from core.utils.id import generate_id


class DocumentService:
    def __init__(self) -> None:
        self._documents = DocumentRepository()
        self._chunks = ChunkRepository()

    def ingest_pdf(self, client, user_id: str, filename: str, pdf_bytes: bytes) -> DocumentSchema:
        document = self._documents.insert(
            client, DocumentSchema(id=generate_id(), user_id=user_id, title=filename, filename=filename)
        )

        try:
            pages = self._extract_pages(pdf_bytes)
        except Exception:
            self._documents.update_status(client, document.id, "failed")
            return self._documents.get_by_id(client, document.id)

        try:
            chunks = []
            chunk_ids, chunk_texts, chunk_metadatas = [], [], []
            for position, (page_number, text) in enumerate(pages):
                chunk = ChunkSchema(
                    id=generate_id(), source_type="document", source_id=document.id,
                    position=position, page_number=page_number, text=text,
                )
                chunks.append(chunk)
                chunk_ids.append(chunk.id)
                chunk_texts.append(text)
                chunk_metadatas.append({"page_number": page_number})

            if chunks:
                self._chunks.insert_many(client, chunks)
                VectorStore(source_id=f"document_{document.id}").add(
                    ids=chunk_ids, documents=chunk_texts, metadatas=chunk_metadatas
                )
        except Exception:
            self._cleanup_orphaned_chunks(client, document.id)
            self._documents.update_status(client, document.id, "failed")
            return self._documents.get_by_id(client, document.id)

        self._documents.update_status(client, document.id, "ready", page_count=len(pages))
        return self._documents.get_by_id(client, document.id)

    def _cleanup_orphaned_chunks(self, client, document_id: str) -> None:
        try:
            client.execute(
                "DELETE FROM public.chunks WHERE source_type='document' AND source_id=%s",
                [document_id],
            )
        except Exception:
            pass

    def _extract_pages(self, pdf_bytes: bytes) -> list[tuple[int, str]]:
        pages = []
        with pymupdf.open(stream=pdf_bytes, filetype="pdf") as doc:
            for page_number, page in enumerate(doc, start=1):
                text = page.get_text().strip()
                if text:
                    pages.append((page_number, text))
        return pages
