# backend/tests/app/study/test_service.py
import uuid

from app.documents.repository import DocumentRepository
from app.documents.schema import DocumentSchema
from app.retrieval.repository import ChunkRepository
from app.retrieval.schema import ChunkSchema
from app.study.repository import PageSummaryRepository
from app.study.service import StudyService
from core.db import get_db_client
from migrations.apply import apply_all


def test_get_or_generate_creates_and_caches_summary():
    apply_all()
    client = get_db_client()
    doc = DocumentRepository().insert(
        client, DocumentSchema(id=uuid.uuid4().hex[:32], user_id=uuid.uuid4().hex[:32], title="Bio", filename="bio.pdf")
    )
    ChunkRepository().insert_many(client, [
        ChunkSchema(id=uuid.uuid4().hex[:32], source_type="document", source_id=doc.id,
                    position=0, page_number=1, text="The mitochondria is the powerhouse of the cell.")
    ])

    first = StudyService().get_or_generate(client, doc.id, 1)
    assert first.explanation
    assert first.key_terms

    cached = PageSummaryRepository().get(client, doc.id, 1)
    assert cached.id == first.id  # second call hits the cache, doesn't regenerate

    second = StudyService().get_or_generate(client, doc.id, 1)
    assert second.id == first.id
