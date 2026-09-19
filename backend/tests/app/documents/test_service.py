import uuid
from unittest.mock import MagicMock, patch

import pymupdf

from app.documents.repository import DocumentRepository
from app.documents.service import DocumentService
from app.ocr.client import OcrServiceError
from app.vectorstore.store import VectorStore
from core.db import get_db_client
from migrations.apply import apply_all


def _make_pdf_bytes(page_texts: list[str]) -> bytes:
    doc = pymupdf.open()
    for text in page_texts:
        page = doc.new_page()
        page.insert_text((72, 72), text)
    return doc.tobytes()


def _image_only_pdf_bytes() -> bytes:
    """A PDF with a rendered image on the page but no extractable text layer --
    the exact shape that fails today (see docs/superpowers/specs/2026-09-18-
    llm-session-provider-and-ocr-design.md's diagnosis of the real failing PDF)."""
    doc = pymupdf.open()
    page = doc.new_page()
    # Insert a tiny blank raster image with no text layer.
    pixmap = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 10, 10))
    pixmap.set_rect(pixmap.irect, (255, 255, 255))
    page.insert_image(page.rect, pixmap=pixmap)
    return doc.tobytes()


def _mixed_text_and_image_pdf_bytes() -> bytes:
    """A 2-page PDF: page one has real, born-digital extractable text; page
    two is a blank raster image with no text layer (same shape as
    `_image_only_pdf_bytes`). Used to pin the per-page-tolerance contract --
    an OCR failure on the image-only page must not fail the whole document,
    and the text page must still ingest normally."""
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "Real text on page one.")
    page2 = doc.new_page()
    pixmap = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 10, 10))
    pixmap.set_rect(pixmap.irect, (255, 255, 255))
    page2.insert_image(page2.rect, pixmap=pixmap)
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
        "SELECT id, page_number FROM public.shiruvox_chunks WHERE source_type='document' AND source_id=%s ORDER BY position",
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


def test_ingest_pdf_page_count_reflects_real_total_pages_not_non_blank_chunks():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]
    # 3 physical pages, but page 2 is blank (no insert_text call) so it yields
    # no chunk. page_count must still be 3, not 2, or a UI iterating 1..page_count
    # would never reach the real page 3.
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "Page one text.")
    doc.new_page()  # blank page, no text
    doc.new_page().insert_text((72, 72), "Page three text.")
    pdf_bytes = doc.tobytes()

    document = DocumentService().ingest_pdf(client, user_id, "gappy.pdf", pdf_bytes)

    assert document.status == "ready"
    assert document.page_count == 3

    _, rows = client.fetch(
        "SELECT page_number FROM public.shiruvox_chunks WHERE source_type='document' AND source_id=%s ORDER BY position",
        [document.id],
    )
    assert [row[0] for row in rows] == [1, 3]


def test_ingest_pdf_marks_failed_when_no_extractable_text():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]
    # a page with no insert_text call has no extractable text at all (mirroring
    # a scanned/image-only PDF) -- must be "failed", not a silent "ready" with
    # 0 chunks that would never be findable by search.
    doc = pymupdf.open()
    doc.new_page()
    pdf_bytes = doc.tobytes()

    document = DocumentService().ingest_pdf(client, user_id, "blank.pdf", pdf_bytes)

    assert document.status == "failed"

    fetched_doc = DocumentRepository().get_by_id(client, document.id)
    assert fetched_doc.status == "failed"


def test_ingest_pdf_cleanup_removes_chroma_vectors_on_embedding_failure():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]
    pdf_bytes = _make_pdf_bytes(["The mitochondria is the powerhouse of the cell.", "Photosynthesis converts light to energy."])

    original_add = VectorStore.add

    def add_then_fail(self, ids, documents, metadatas=None):
        # simulate VectorStore.add partially succeeding (vectors really get
        # written to Chroma) before a later failure is raised.
        original_add(self, ids, documents, metadatas)
        raise RuntimeError("embedding backend unavailable after partial add")

    with patch("app.documents.service.VectorStore.add", add_then_fail):
        document = DocumentService().ingest_pdf(client, user_id, "biology.pdf", pdf_bytes)

    assert document.status == "failed"

    _, rows = client.fetch(
        "SELECT id FROM public.shiruvox_chunks WHERE source_type='document' AND source_id=%s",
        [document.id],
    )
    assert rows == []

    # the vectors that the partially-successful add() wrote to Chroma must also
    # be gone -- not just the Postgres chunk rows.
    hits = VectorStore(source_id=f"document_{document.id}").query(query_text="mitochondria", n_results=5)
    assert hits == []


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
        "SELECT id FROM public.shiruvox_chunks WHERE source_type='document' AND source_id=%s",
        [document.id],
    )
    assert rows == []


def test_image_only_pdf_triggers_ocr_and_ingests_successfully():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]
    service = DocumentService()

    with patch("app.documents.service.select_ocr_engine", return_value="paddleocr_vl"), \
         patch("app.documents.service.PaddleOcrClient") as mock_client_cls:
        mock_client_cls.return_value.transcribe_pages.return_value = "Transcribed page text."

        document = service.ingest_pdf(client, user_id, "scanned.pdf", _image_only_pdf_bytes())

    assert document.status == "ready"
    assert document.page_count == 1


def test_image_only_pdf_falls_back_to_vision_llm_and_ingests():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]
    service = DocumentService()

    with patch("app.documents.service.select_ocr_engine", return_value="vision_llm"), \
         patch("app.documents.service.get_provider") as mock_get_provider:
        mock_provider = MagicMock()
        mock_provider.complete.return_value.text = (
            '{"extracted_info": "Transcribed via vision LLM.", "explained_simple": "It means X.", "key_terms": "x"}'
        )
        mock_get_provider.return_value = mock_provider

        document = service.ingest_pdf(client, user_id, "scanned.pdf", _image_only_pdf_bytes())

    assert document.status == "ready"


def test_image_only_pdf_stays_failed_if_ocr_call_fails():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]
    service = DocumentService()

    with patch("app.documents.service.select_ocr_engine", return_value="paddleocr_vl"), \
         patch("app.documents.service.PaddleOcrClient") as mock_client_cls:
        mock_client_cls.return_value.transcribe_pages.side_effect = Exception("service down")

        document = service.ingest_pdf(client, user_id, "scanned.pdf", _image_only_pdf_bytes())

    assert document.status == "failed"


def test_image_only_pdf_vision_llm_fallback_honors_session_provider():
    # C1 (final whole-branch review): the OCR vision-LLM fallback must send
    # the session's chosen provider, not silently substitute the server's
    # default provider -- a session API key must never be sent to a
    # provider the user didn't choose.
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]
    service = DocumentService()

    with patch("app.documents.service.select_ocr_engine", return_value="vision_llm"), \
         patch("app.documents.service.get_provider") as mock_get_provider:
        mock_provider = MagicMock()
        mock_provider.complete.return_value.text = (
            '{"extracted_info": "Transcribed via vision LLM.", "explained_simple": "It means X.", "key_terms": "x"}'
        )
        mock_get_provider.return_value = mock_provider

        document = service.ingest_pdf(
            client, user_id, "scanned.pdf", _image_only_pdf_bytes(),
            provider_name="anthropic", api_key="sk-ant-session-key",
        )

    assert document.status == "ready"
    mock_get_provider.assert_called_with("anthropic", api_key="sk-ant-session-key")


def test_image_only_pdf_vision_llm_fallback_falls_back_to_server_default_when_no_session_provider(monkeypatch):
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]
    service = DocumentService()

    # Only override llm_default_provider on the real settings singleton --
    # patching get_settings() wholesale (returning a bare MagicMock) also
    # breaks ingest_pdf's unrelated `document_storage_dir` lookup, which
    # would try to mkdir a literal "MagicMock(...)" path.
    from core.config.settings import get_settings as real_get_settings

    monkeypatch.setattr(real_get_settings(), "llm_default_provider", "openai")

    with patch("app.documents.service.select_ocr_engine", return_value="vision_llm"), \
         patch("app.documents.service.get_provider") as mock_get_provider:
        mock_provider = MagicMock()
        mock_provider.complete.return_value.text = (
            '{"extracted_info": "Transcribed via vision LLM.", "explained_simple": "It means X.", "key_terms": "x"}'
        )
        mock_get_provider.return_value = mock_provider

        document = service.ingest_pdf(client, user_id, "scanned.pdf", _image_only_pdf_bytes())

    assert document.status == "ready"
    mock_get_provider.assert_called_with("openai", api_key=None)


def test_mixed_document_stays_ready_when_ocr_fails_on_image_only_page():
    # Regression for the Task 7 parked ruling / final whole-branch review's
    # I3: a mixed document (one text page + one image-only page) must reach
    # "ready" even when the OCR service errors on the image-only page --
    # per-page tolerance means that page contributes no/blank text rather
    # than failing the whole document.
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]
    service = DocumentService()

    with patch("app.documents.service.select_ocr_engine", return_value="paddleocr_vl"), \
         patch("app.documents.service.PaddleOcrClient") as mock_client_cls:
        mock_client_cls.return_value.transcribe_pages.side_effect = OcrServiceError("service down")

        document = service.ingest_pdf(client, user_id, "mixed.pdf", _mixed_text_and_image_pdf_bytes())

    assert document.status == "ready"
    assert document.page_count == 2

    _, rows = client.fetch(
        "SELECT page_number, text FROM public.shiruvox_chunks WHERE source_type='document' AND source_id=%s ORDER BY position",
        [document.id],
    )
    # The text page ingested normally; the image-only page's OCR failure
    # means it contributes no chunk at all (empty transcription is dropped,
    # never stored as a findable chunk) rather than failing the document.
    assert [row[0] for row in rows] == [1]
    assert rows[0][1] == "Real text on page one."
