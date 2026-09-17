from typing import Optional

from app.documents.constant import DOCUMENT_TAGS_TABLE, DOCUMENTS_TABLE, TAGS_TABLE
from app.documents.schema import DocumentSchema, TagSchema
from core.utils.id import generate_id


def _row_to_dict(cols: list[str], row: tuple) -> dict:
    return dict(zip(cols, row))


def _dict_to_document(r: dict) -> DocumentSchema:
    return DocumentSchema(
        id=r["id"], user_id=r["user_id"], title=r["title"], filename=r["filename"],
        page_count=r.get("page_count"), status=r["status"], storage_path=r.get("storage_path"),
        created_by=r.get("created_by"), updated_by=r.get("updated_by"),
        created_at=r.get("created_at"), updated_at=r.get("updated_at"), deleted_at=r.get("deleted_at"),
    )


def _dict_to_tag(r: dict) -> TagSchema:
    return TagSchema(id=r["id"], user_id=r["user_id"], name=r["name"])


class DocumentRepository:
    def insert(self, client, doc: DocumentSchema) -> DocumentSchema:
        client.execute(
            f"""INSERT INTO {DOCUMENTS_TABLE}
                (id, user_id, title, filename, status, storage_path, created_by, updated_by)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
            [doc.id, doc.user_id, doc.title, doc.filename, doc.status, doc.storage_path,
             doc.created_by, doc.updated_by],
        )
        return self.get_by_id(client, doc.id)

    def get_by_id(self, client, id: str) -> Optional[DocumentSchema]:
        sql = f"SELECT * FROM {DOCUMENTS_TABLE} WHERE id = %s AND deleted_at IS NULL"
        cols, rows = client.fetch(sql, [id])
        if not rows:
            return None
        return _dict_to_document(_row_to_dict(cols, rows[0]))

    def list_by_user(self, client, user_id: str) -> list[DocumentSchema]:
        sql = f"SELECT * FROM {DOCUMENTS_TABLE} WHERE user_id = %s AND deleted_at IS NULL ORDER BY created_at DESC"
        cols, rows = client.fetch(sql, [user_id])
        return [_dict_to_document(_row_to_dict(cols, row)) for row in rows]

    def update_status(self, client, id: str, status: str, page_count: Optional[int] = None) -> None:
        client.execute(
            f"UPDATE {DOCUMENTS_TABLE} SET status = %s, page_count = COALESCE(%s, page_count), updated_at = now() WHERE id = %s",
            [status, page_count, id],
        )

    def update_storage_path(self, client, id: str, storage_path: str) -> None:
        client.execute(
            f"UPDATE {DOCUMENTS_TABLE} SET storage_path = %s, updated_at = now() WHERE id = %s",
            [storage_path, id],
        )

    def soft_delete(self, client, id: str) -> None:
        client.execute(
            f"UPDATE {DOCUMENTS_TABLE} SET deleted_at = now(), updated_at = now() WHERE id = %s",
            [id],
        )


class TagRepository:
    def get_or_create(self, client, user_id: str, name: str) -> TagSchema:
        tag_id = generate_id()
        client.execute(
            f"INSERT INTO {TAGS_TABLE} (id, user_id, name) VALUES (%s, %s, %s) "
            f"ON CONFLICT (user_id, name) DO UPDATE SET name = EXCLUDED.name",
            [tag_id, user_id, name],
        )
        cols, rows = client.fetch(
            f"SELECT * FROM {TAGS_TABLE} WHERE user_id = %s AND name = %s AND deleted_at IS NULL",
            [user_id, name],
        )
        if not rows:
            return None
        return _dict_to_tag(_row_to_dict(cols, rows[0]))

    def assign(self, client, document_id: str, tag_id: str) -> None:
        client.execute(
            f"INSERT INTO {DOCUMENT_TAGS_TABLE} (document_id, tag_id) VALUES (%s, %s) "
            f"ON CONFLICT (document_id, tag_id) DO NOTHING",
            [document_id, tag_id],
        )

    def list_for_document(self, client, document_id: str) -> list[TagSchema]:
        sql = f"""
            SELECT t.* FROM {TAGS_TABLE} t
            JOIN {DOCUMENT_TAGS_TABLE} dt ON dt.tag_id = t.id
            WHERE dt.document_id = %s AND t.deleted_at IS NULL
            ORDER BY t.name
        """
        cols, rows = client.fetch(sql, [document_id])
        return [TagSchema(id=r["id"], user_id=r["user_id"], name=r["name"]) for r in
                (dict(zip(cols, row)) for row in rows)]
