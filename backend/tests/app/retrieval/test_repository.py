import uuid

from app.retrieval.repository import ChunkRepository
from app.retrieval.schema import ChunkSchema
from core.db import get_db_client
from migrations.apply import apply_all


def _chunk(source_id: str, position: int, text: str, page_number=None) -> ChunkSchema:
    return ChunkSchema(
        id=uuid.uuid4().hex[:32],
        source_type="document",
        source_id=source_id,
        position=position,
        text=text,
        page_number=page_number,
    )


def test_insert_many_and_get_by_ids():
    apply_all()
    client = get_db_client()
    source_id = uuid.uuid4().hex[:32]
    chunks = [_chunk(source_id, 0, "the mitochondria is the powerhouse of the cell", page_number=1)]

    ChunkRepository().insert_many(client, chunks)
    fetched = ChunkRepository().get_by_ids(client, [chunks[0].id])

    assert len(fetched) == 1
    assert fetched[0].text == chunks[0].text
    assert fetched[0].page_number == 1


def test_keyword_search_ranks_matching_chunk_first():
    apply_all()
    client = get_db_client()
    source_id = uuid.uuid4().hex[:32]
    chunks = [
        _chunk(source_id, 0, "the mitochondria is the powerhouse of the cell", page_number=1),
        _chunk(source_id, 1, "photosynthesis converts sunlight into chemical energy", page_number=2),
    ]
    ChunkRepository().insert_many(client, chunks)

    result_ids = ChunkRepository().keyword_search(client, "document", source_id, "mitochondria powerhouse")

    assert result_ids[0] == chunks[0].id


def test_keyword_search_respects_page_window():
    apply_all()
    client = get_db_client()
    source_id = uuid.uuid4().hex[:32]
    chunks = [
        _chunk(source_id, 0, "energy energy energy metabolism", page_number=1),
        _chunk(source_id, 1, "energy energy energy metabolism", page_number=10),
    ]
    ChunkRepository().insert_many(client, chunks)

    result_ids = ChunkRepository().keyword_search(
        client, "document", source_id, "energy metabolism", page_number=1, page_window=2
    )

    assert result_ids == [chunks[0].id]
