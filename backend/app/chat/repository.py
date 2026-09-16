from typing import Optional

from psycopg.types.json import Json

from app.chat.constant import CONVERSATIONS_TABLE, MESSAGES_TABLE
from app.chat.schema import ConversationSchema, MessageSchema
from core.utils.id import generate_id


def _dict_to_conversation(r: dict) -> ConversationSchema:
    return ConversationSchema(
        id=r["id"], user_id=r["user_id"], source_type=r["source_type"], source_id=r["source_id"],
        created_by=r.get("created_by"), updated_by=r.get("updated_by"),
        created_at=r.get("created_at"), updated_at=r.get("updated_at"), deleted_at=r.get("deleted_at"),
    )


def _dict_to_message(r: dict) -> MessageSchema:
    return MessageSchema(
        id=r["id"], conversation_id=r["conversation_id"], role=r["role"], content=r["content"],
        persona_id=r.get("persona_id"), citations=r.get("citations") or [], status=r["status"],
        created_at=r.get("created_at"),
    )


class ConversationRepository:
    def get_or_create(self, client, user_id: str, source_type: str, source_id: str) -> ConversationSchema:
        cols, rows = client.fetch(
            f"SELECT * FROM {CONVERSATIONS_TABLE} WHERE user_id=%s AND source_type=%s AND source_id=%s AND deleted_at IS NULL",
            [user_id, source_type, source_id],
        )
        if rows:
            return _dict_to_conversation(dict(zip(cols, rows[0])))

        conv_id = generate_id()
        client.execute(
            f"INSERT INTO {CONVERSATIONS_TABLE} (id, user_id, source_type, source_id, created_by, updated_by) "
            f"VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT (user_id, source_type, source_id) DO NOTHING",
            [conv_id, user_id, source_type, source_id, user_id, user_id],
        )
        return self.get_or_create(client, user_id, source_type, source_id)

    def get_by_id(self, client, id: str) -> Optional[ConversationSchema]:
        cols, rows = client.fetch(f"SELECT * FROM {CONVERSATIONS_TABLE} WHERE id=%s AND deleted_at IS NULL", [id])
        if not rows:
            return None
        return _dict_to_conversation(dict(zip(cols, rows[0])))

    def list_by_user(self, client, user_id: str) -> list[ConversationSchema]:
        cols, rows = client.fetch(
            f"SELECT * FROM {CONVERSATIONS_TABLE} WHERE user_id=%s AND deleted_at IS NULL ORDER BY updated_at DESC",
            [user_id],
        )
        return [_dict_to_conversation(dict(zip(cols, row))) for row in rows]


class MessageRepository:
    def insert(self, client, message: MessageSchema) -> MessageSchema:
        client.execute(
            f"INSERT INTO {MESSAGES_TABLE} (id, conversation_id, role, persona_id, content, citations, status) "
            f"VALUES (%s, %s, %s, %s, %s, %s, %s)",
            [message.id, message.conversation_id, message.role, message.persona_id, message.content,
             Json(message.citations), message.status],
        )
        cols, rows = client.fetch(f"SELECT * FROM {MESSAGES_TABLE} WHERE id=%s", [message.id])
        return _dict_to_message(dict(zip(cols, rows[0])))

    def list_by_conversation(self, client, conversation_id: str, page: int = 1, page_size: int = 50) -> tuple[list[MessageSchema], int]:
        _, count_rows = client.fetch(
            f"SELECT COUNT(*) FROM {MESSAGES_TABLE} WHERE conversation_id=%s", [conversation_id]
        )
        total = count_rows[0][0]

        offset = (page - 1) * page_size
        cols, rows = client.fetch(
            f"SELECT * FROM {MESSAGES_TABLE} WHERE conversation_id=%s ORDER BY created_at ASC LIMIT %s OFFSET %s",
            [conversation_id, page_size, offset],
        )
        return [_dict_to_message(dict(zip(cols, row))) for row in rows], total
