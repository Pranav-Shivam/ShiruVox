import uuid

from fastapi.testclient import TestClient

from app.auth.repository import UserRepository
from app.auth.schema import UserSchema
from app.documents.repository import DocumentRepository
from app.documents.schema import DocumentSchema
from app.retrieval.repository import ChunkRepository
from app.retrieval.schema import ChunkSchema
from app.vectorstore.store import VectorStore
from app.youtube.repository import VideoRepository
from app.youtube.schema import VideoSchema
from core.db import get_db_client
from core.security.jwt import create_access_token
from main import app
from migrations.apply import apply_all

client = TestClient(app)


def _auth_header() -> tuple[dict, str]:
    apply_all()
    db = get_db_client()
    user = UserRepository().insert(
        db, UserSchema(id=uuid.uuid4().hex[:32], email=f"retrieval-{uuid.uuid4().hex[:8]}@example.com", password_hash="x")
    )
    token = create_access_token({"sub": user.id, "email": user.email})
    return {"Authorization": f"Bearer {token}"}, user.id


def test_search_returns_matching_chunk():
    db = get_db_client()
    headers, user_id = _auth_header()
    doc = DocumentRepository().insert(
        db, DocumentSchema(id=uuid.uuid4().hex[:32], user_id=user_id, title="everest", filename="everest.pdf", status="ready")
    )
    source_id = doc.id
    chunk = ChunkSchema(
        id=uuid.uuid4().hex[:32],
        source_type="document",
        source_id=source_id,
        position=0,
        text="Mount Everest is the tallest mountain above sea level on Earth.",
        page_number=1,
    )
    ChunkRepository().insert_many(db, [chunk])
    VectorStore(source_id=f"document_{source_id}").add(
        ids=[chunk.id], documents=[chunk.text], metadatas=[{"page_number": 1}]
    )

    response = client.post(
        "/api/v1/retrieval/search",
        headers=headers,
        json={"source_type": "document", "source_id": source_id, "query": "tallest mountain", "n_results": 3},
    )

    assert response.status_code == 200
    hits = response.json()["data"]["hits"]
    assert any(h["chunk_id"] == chunk.id for h in hits)


def test_search_on_another_users_document_returns_404():
    db = get_db_client()
    headers_a, user_a = _auth_header()
    headers_b, _ = _auth_header()
    doc = DocumentRepository().insert(
        db, DocumentSchema(id=uuid.uuid4().hex[:32], user_id=user_a, title="everest", filename="everest.pdf", status="ready")
    )
    source_id = doc.id
    chunk = ChunkSchema(
        id=uuid.uuid4().hex[:32],
        source_type="document",
        source_id=source_id,
        position=0,
        text="Mount Everest is the tallest mountain above sea level on Earth.",
        page_number=1,
    )
    ChunkRepository().insert_many(db, [chunk])
    VectorStore(source_id=f"document_{source_id}").add(
        ids=[chunk.id], documents=[chunk.text], metadatas=[{"page_number": 1}]
    )

    response = client.post(
        "/api/v1/retrieval/search",
        headers=headers_b,
        json={"source_type": "document", "source_id": source_id, "query": "tallest mountain", "n_results": 3},
    )

    assert response.status_code == 404


def test_search_on_another_users_video_returns_404():
    db = get_db_client()
    headers_a, user_a = _auth_header()
    headers_b, _ = _auth_header()
    video = VideoRepository().insert(
        db, VideoSchema(id=uuid.uuid4().hex[:32], user_id=user_a, url="https://youtu.be/dQw4w9WgXcQ",
                         video_id="dQw4w9WgXcQ", status="ready")
    )
    source_id = video.id
    chunk = ChunkSchema(
        id=uuid.uuid4().hex[:32],
        source_type="video",
        source_id=source_id,
        position=0,
        text="Mount Everest is the tallest mountain above sea level on Earth.",
        timestamp_seconds=0,
    )
    ChunkRepository().insert_many(db, [chunk])
    VectorStore(source_id=f"video_{source_id}").add(
        ids=[chunk.id], documents=[chunk.text], metadatas=[{"timestamp_seconds": 0}]
    )

    response = client.post(
        "/api/v1/retrieval/search",
        headers=headers_b,
        json={"source_type": "video", "source_id": source_id, "query": "tallest mountain", "n_results": 3},
    )

    assert response.status_code == 404


def test_search_with_no_authorization_header_is_rejected():
    response = client.post(
        "/api/v1/retrieval/search",
        json={"source_type": "document", "source_id": uuid.uuid4().hex[:32], "query": "anything", "n_results": 3},
    )

    # No Authorization header at all must never reach the search logic. FastAPI's
    # required-Header() validation rejects this before the route body ever runs
    # (this codebase's existing bad_request()-based auth failures are 400s once a
    # header is present but invalid; a wholly missing header is a 422).
    assert response.status_code in (401, 422)
    assert response.status_code != 200


def test_search_with_invalid_source_type_returns_422():
    headers, _ = _auth_header()

    response = client.post(
        "/api/v1/retrieval/search",
        headers=headers,
        json={"source_type": "!!", "source_id": uuid.uuid4().hex[:32], "query": "anything", "n_results": 3},
    )

    assert response.status_code == 422
