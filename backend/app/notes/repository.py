from app.notes.constant import NOTES_TABLE
from app.notes.schema import NoteSchema
from core.utils.id import generate_id


def _dict_to_note(r: dict) -> NoteSchema:
    return NoteSchema(id=r["id"], user_id=r["user_id"], source_type=r["source_type"], source_id=r["source_id"],
                       content=r["content"], updated_at=r.get("updated_at"))


class NoteRepository:
    def get_or_create(self, client, user_id: str, source_type: str, source_id: str) -> NoteSchema:
        cols, rows = client.fetch(
            f"SELECT * FROM {NOTES_TABLE} WHERE user_id=%s AND source_type=%s AND source_id=%s",
            [user_id, source_type, source_id],
        )
        if rows:
            return _dict_to_note(dict(zip(cols, rows[0])))

        note_id = generate_id()
        client.execute(
            f"INSERT INTO {NOTES_TABLE} (id, user_id, source_type, source_id, content) VALUES (%s, %s, %s, %s, '') "
            f"ON CONFLICT (user_id, source_type, source_id) DO NOTHING",
            [note_id, user_id, source_type, source_id],
        )
        return self.get_or_create(client, user_id, source_type, source_id)

    def get_by_id(self, client, id: str):
        cols, rows = client.fetch(f"SELECT * FROM {NOTES_TABLE} WHERE id=%s", [id])
        if not rows:
            return None
        return _dict_to_note(dict(zip(cols, rows[0])))

    def update_content(self, client, id: str, content: str) -> NoteSchema:
        client.execute(f"UPDATE {NOTES_TABLE} SET content=%s, updated_at=now() WHERE id=%s", [content, id])
        return self.get_by_id(client, id)
