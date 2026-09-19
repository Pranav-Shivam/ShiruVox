# backend/tests/app/study/test_repository.py
import uuid

from app.documents.repository import DocumentRepository
from app.documents.schema import DocumentSchema
from app.study.repository import PageSummaryRepository
from app.study.schema import PageSummarySchema
from core.db import get_db_client
from migrations.apply import apply_all


def test_insert_and_get_page_summary():
    apply_all()
    client = get_db_client()
    doc = DocumentRepository().insert(
        client, DocumentSchema(id=uuid.uuid4().hex[:32], user_id=uuid.uuid4().hex[:32], title="Bio", filename="bio.pdf")
    )

    PageSummaryRepository().insert(
        client, PageSummarySchema(id=uuid.uuid4().hex[:32], document_id=doc.id, page_number=1,
                                    extracted_info="Cell energy is made by mitochondria.",
                                    explained_simple="Explains cell energy.", key_terms="mitochondria, ATP")
    )
    fetched = PageSummaryRepository().get(client, doc.id, 1)

    assert fetched is not None
    assert fetched.extracted_info == "Cell energy is made by mitochondria."
    assert fetched.explained_simple == "Explains cell energy."


def test_get_returns_none_when_not_cached():
    apply_all()
    client = get_db_client()
    assert PageSummaryRepository().get(client, "no-such-doc", 1) is None
