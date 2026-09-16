import uuid
from concurrent.futures import ThreadPoolExecutor

from app.documents.repository import DocumentRepository, TagRepository
from app.documents.schema import DocumentSchema
from core.db import get_db_client
from migrations.apply import apply_all


def test_insert_and_get_document():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]
    doc = DocumentSchema(id=uuid.uuid4().hex[:32], user_id=user_id, title="Bio 101", filename="bio101.pdf")

    inserted = DocumentRepository().insert(client, doc)
    fetched = DocumentRepository().get_by_id(client, inserted.id)

    assert fetched.title == "Bio 101"
    assert fetched.status == "pending"


def test_update_status_and_page_count():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]
    doc = DocumentSchema(id=uuid.uuid4().hex[:32], user_id=user_id, title="Bio 101", filename="bio101.pdf")
    DocumentRepository().insert(client, doc)

    DocumentRepository().update_status(client, doc.id, "ready", page_count=12)
    fetched = DocumentRepository().get_by_id(client, doc.id)

    assert fetched.status == "ready"
    assert fetched.page_count == 12


def test_list_by_user_excludes_other_users():
    apply_all()
    client = get_db_client()
    user_a = uuid.uuid4().hex[:32]
    user_b = uuid.uuid4().hex[:32]
    DocumentRepository().insert(client, DocumentSchema(id=uuid.uuid4().hex[:32], user_id=user_a, title="A", filename="a.pdf"))
    DocumentRepository().insert(client, DocumentSchema(id=uuid.uuid4().hex[:32], user_id=user_b, title="B", filename="b.pdf"))

    results = DocumentRepository().list_by_user(client, user_a)

    assert len(results) == 1
    assert results[0].title == "A"


def test_tag_get_or_create_and_assign():
    apply_all()
    client = get_db_client()
    user_id = uuid.uuid4().hex[:32]
    doc = DocumentSchema(id=uuid.uuid4().hex[:32], user_id=user_id, title="Bio 101", filename="bio101.pdf")
    DocumentRepository().insert(client, doc)

    tag = TagRepository().get_or_create(client, user_id, "biology")
    same_tag = TagRepository().get_or_create(client, user_id, "biology")
    TagRepository().assign(client, doc.id, tag.id)

    assert tag.id == same_tag.id
    tags = TagRepository().list_for_document(client, doc.id)
    assert [t.name for t in tags] == ["biology"]


def test_tag_get_or_create_concurrent_race():
    """Test that concurrent get_or_create calls don't crash and return same tag_id."""
    apply_all()
    user_id = uuid.uuid4().hex[:32]
    tag_name = "racetag"
    results = []
    errors = []

    def concurrent_get_or_create():
        try:
            client = get_db_client()
            tag = TagRepository().get_or_create(client, user_id, tag_name)
            results.append(tag)
        except Exception as e:
            errors.append(e)

    with ThreadPoolExecutor(max_workers=8) as executor:
        futures = [executor.submit(concurrent_get_or_create) for _ in range(8)]
        for future in futures:
            future.result()

    # Verify no exceptions were raised
    assert len(errors) == 0, f"Unexpected errors: {errors}"

    # Verify all 8 concurrent calls returned successfully
    assert len(results) == 8, f"Expected 8 results, got {len(results)}"

    # Verify all returned the same tag_id (not different tags for same name)
    tag_ids = [tag.id for tag in results]
    assert len(set(tag_ids)) == 1, f"Expected all tags to have same id, but got {set(tag_ids)}"

    # Verify all have same user_id and name
    for tag in results:
        assert tag.user_id == user_id
        assert tag.name == tag_name
