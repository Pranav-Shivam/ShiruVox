import uuid

from app.documents.repository import DocumentRepository
from app.documents.schema import DocumentSchema
from app.retrieval.repository import ChunkRepository
from app.retrieval.schema import ChunkSchema
from app.search.service import SearchService
from app.vectorstore.store import VectorStore
from core.db import get_db_client
from migrations.apply import apply_all


def test_global_search_finds_hits_across_multiple_documents():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]

    doc_a = DocumentRepository().insert(client, DocumentSchema(id=uuid.uuid4().hex[:32], user_id=user_id, title="A", filename="a.pdf"))
    doc_b = DocumentRepository().insert(client, DocumentSchema(id=uuid.uuid4().hex[:32], user_id=user_id, title="B", filename="b.pdf"))

    chunk_a = ChunkSchema(id=uuid.uuid4().hex[:32], source_type="document", source_id=doc_a.id, position=0,
                            page_number=1, text="The Great Wall of China is visible from space, a common myth.")
    chunk_b = ChunkSchema(id=uuid.uuid4().hex[:32], source_type="document", source_id=doc_b.id, position=0,
                            page_number=1, text="Photosynthesis occurs in the chloroplasts of plant cells.")
    ChunkRepository().insert_many(client, [chunk_a, chunk_b])
    VectorStore(source_id=f"document_{doc_a.id}").add(ids=[chunk_a.id], documents=[chunk_a.text], metadatas=[{"page_number": 1}])
    VectorStore(source_id=f"document_{doc_b.id}").add(ids=[chunk_b.id], documents=[chunk_b.text], metadatas=[{"page_number": 1}])

    hits = SearchService().global_search(client, user_id, "Great Wall of China")

    assert any(h.chunk_id == chunk_a.id for h in hits)


def test_global_search_excludes_other_users_sources():
    apply_all()
    client = get_db_client()
    user_a = uuid.uuid4().hex[:32]
    user_b = uuid.uuid4().hex[:32]

    doc_b = DocumentRepository().insert(client, DocumentSchema(id=uuid.uuid4().hex[:32], user_id=user_b, title="B", filename="b.pdf"))
    chunk_b = ChunkSchema(id=uuid.uuid4().hex[:32], source_type="document", source_id=doc_b.id, position=0,
                            page_number=1, text="This belongs to user B only.")
    ChunkRepository().insert_many(client, [chunk_b])
    VectorStore(source_id=f"document_{doc_b.id}").add(ids=[chunk_b.id], documents=[chunk_b.text], metadatas=[{"page_number": 1}])

    hits = SearchService().global_search(client, user_a, "belongs to user B")

    assert all(h.chunk_id != chunk_b.id for h in hits)
