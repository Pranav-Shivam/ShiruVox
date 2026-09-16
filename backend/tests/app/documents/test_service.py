import uuid
from unittest.mock import patch

import pymupdf

from app.documents.repository import DocumentRepository
from app.documents.service import DocumentService
from core.db import get_db_client
from migrations.apply import apply_all


def _make_pdf_bytes(page_texts: list[str]) -> bytes:
    doc = pymupdf.open()
    for text in page_texts:
        page = doc.new_page()
        page.insert_text((72, 72), text)
    return doc.tobytes()


def test_ingest_pdf_creates_document_and_chunks_per_page():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]
    pdf_bytes = _make_pdf_bytes(["The mitochondria is the powerhouse of the cell.", "Photosynthesis converts light to energy."])

    document = DocumentService().ingest_pdf(client, user_id, "biology.pdf", pdf_bytes)

    assert document.status == "ready"
    assert document.page_count == 2

    fetched_doc = DocumentRepository().get_by_id(client, document.id)
    assert fetched_doc.status == "ready"

    # both pages became chunks with correct page numbers
    _, rows = client.fetch(
        "SELECT id, page_number FROM public.chunks WHERE source_type='document' AND source_id=%s ORDER BY position",
        [document.id],
    )
    assert len(rows) == 2
    assert [row[1] for row in rows] == [1, 2]


def test_ingest_pdf_marks_failed_on_corrupt_input():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]

    document = DocumentService().ingest_pdf(client, user_id, "corrupt.pdf", b"not a real pdf")

    assert document.status == "failed"


def test_ingest_pdf_marks_failed_and_cleans_up_chunks_when_embedding_fails():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]
    pdf_bytes = _make_pdf_bytes(["The mitochondria is the powerhouse of the cell.", "Photosynthesis converts light to energy."])

    with patch("app.documents.service.VectorStore.add", side_effect=RuntimeError("embedding backend unavailable")):
        document = DocumentService().ingest_pdf(client, user_id, "biology.pdf", pdf_bytes)

    # no exception propagated, and the document is not left stuck at "pending"
    assert document.status == "failed"

    fetched_doc = DocumentRepository().get_by_id(client, document.id)
    assert fetched_doc.status == "failed"

    # chunks that were inserted before the embed failure must not remain orphaned
    _, rows = client.fetch(
        "SELECT id FROM public.chunks WHERE source_type='document' AND source_id=%s",
        [document.id],
    )
    assert rows == []
