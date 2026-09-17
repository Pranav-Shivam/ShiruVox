import uuid

from app.retrieval.repository import ChunkRepository
from app.retrieval.schema import ChunkSchema
from app.voice.tools.query_documents import QueryDocumentsTool
from app.vectorstore.store import VectorStore
from core.db import get_db_client
from migrations.apply import apply_all


def _seed_document_chunk(client, user_id: str, text: str) -> None:
    from app.documents.repository import DocumentRepository
    from app.documents.schema import DocumentSchema

    document_id = uuid.uuid4().hex[:32]
    DocumentRepository().insert(
        client, DocumentSchema(id=document_id, user_id=user_id, title="doc", filename="f.pdf",
                                status="ready", page_count=1)
    )
    chunk = ChunkSchema(id=uuid.uuid4().hex[:32], source_type="document", source_id=document_id,
                         position=0, page_number=1, text=text)
    ChunkRepository().insert_many(client, [chunk])
    VectorStore(source_id=f"document_{document_id}").add(ids=[chunk.id], documents=[text], metadatas=[{"page_number": 1}])


async def test_query_documents_returns_content_from_the_users_own_document():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]
    _seed_document_chunk(client, user_id, "The mitochondria is the powerhouse of the cell.")

    tool = QueryDocumentsTool(user_id=user_id)
    result = await tool.run(query="What is the powerhouse of the cell?")

    assert result.ok
    assert "mitochondria" in result.content.lower()


async def test_query_documents_never_returns_another_users_content():
    # Direct regression test for the IDOR bug class Plan 2a's final review found
    # four times: QueryDocumentsTool must be structurally unable to return
    # another user's document content, since it only ever uses the user_id
    # bound at construction — there is no source_id/user_id in `run`'s signature
    # for a malicious or buggy caller to override.
    apply_all()
    client = get_db_client()
    owner_id = uuid.uuid4().hex[:32]
    other_user_id = uuid.uuid4().hex[:32]
    _seed_document_chunk(client, owner_id, "The secret launch code is Zephyr-9.")

    tool = QueryDocumentsTool(user_id=other_user_id)
    result = await tool.run(query="What is the secret launch code?")

    assert result.ok
    assert "zephyr" not in result.content.lower()


async def test_query_documents_reports_no_results_gracefully():
    apply_all()
    tool = QueryDocumentsTool(user_id=uuid.uuid4().hex[:32])

    result = await tool.run(query="something that matches nothing at all")

    assert result.ok
    assert "no matching content" in result.content.lower()
